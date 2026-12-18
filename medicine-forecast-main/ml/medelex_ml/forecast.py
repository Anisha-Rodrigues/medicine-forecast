"""Demand forecasting for Medelex.

Data in:  daily sales per medicine (see CONTRACT.md).
Data out: daily forecasts with ranges, plus 7-day and 30-day totals.

Models compared on the same rolling-origin split:
  baselines  : ma28 (28-day average), snaive (same weekday, last 4 weeks)
  intermittent: croston, sba (Croston with Syntetos-Boylan correction)
  learners   : ridge (linear), rf (random forest), xgb (XGBoost)
  deep       : lstm, and hybrid = LSTM and XGBoost blended by inverse squared RMSE
A champion is chosen per demand class (smooth / erratic / intermittent / lumpy).
"""
from __future__ import annotations
import json, os, time
import numpy as np, pandas as pd, joblib
from . import config as C

BASELINES = ("ma28", "snaive", "croston", "sba")
LEARNERS = ("ridge", "rf", "xgb")
DEEP = ("lstm", "hybrid")


# ----------------------------------------------------------------- data helpers
def to_matrix(sales: pd.DataFrame, ids=None):
    """Long sales table -> (ids, dates, Y[n,T], stockout[n,T]). Missing days become 0 sales."""
    s = sales.copy()
    s["date"] = pd.to_datetime(s["date"])
    if "stockout" not in s:
        s["stockout"] = 0
    if ids is None:
        ids = sorted(s.medicine_id.unique())
    dates = pd.date_range(s.date.min(), s.date.max(), freq="D")
    Y = np.zeros((len(ids), len(dates)))
    SO = np.zeros_like(Y)
    pos = {m: i for i, m in enumerate(ids)}
    for m, g in s.groupby("medicine_id"):
        if m not in pos:
            continue
        idx = (g.date - dates[0]).dt.days.values
        Y[pos[m], idx] = g.units_sold.values
        SO[pos[m], idx] = g.stockout.values
    return list(ids), dates, Y, SO


def classify_demand(y: np.ndarray) -> str:
    """Syntetos-Boylan classes from the last 365 days of one series."""
    y = y[-365:]
    nz = y[y > 0]
    if len(nz) < 3:
        return "intermittent"
    adi = len(y) / len(nz)
    cv2 = (nz.std() / nz.mean()) ** 2
    if adi < C.ADI_CUT:
        return "smooth" if cv2 < C.CV2_CUT else "erratic"
    return "intermittent" if cv2 < C.CV2_CUT else "lumpy"


def metrics(actual: np.ndarray, pred: np.ndarray) -> dict:
    a, p = actual.ravel(), pred.ravel()
    tot = max(a.sum(), 1e-9)
    return dict(mae=float(np.abs(a - p).mean()), rmse=float(np.sqrt(((a - p) ** 2).mean())),
                wape=float(np.abs(a - p).sum() / tot), bias=float((p - a).sum() / tot))


def wape_7d(actual: np.ndarray, pred: np.ndarray) -> float:
    """WAPE on non-overlapping 7-day totals (the first 28 days of a 30-day horizon)."""
    k = (actual.shape[1] // 7) * 7
    a = actual[:, :k].reshape(actual.shape[0], -1, 7).sum(2)
    p = pred[:, :k].reshape(pred.shape[0], -1, 7).sum(2)
    return float(np.abs(a - p).sum() / max(a.sum(), 1e-9))


# ----------------------------------------------------------------- baselines
def f_ma28(Y, origin, h, dates=None):
    return np.repeat(Y[:, max(0, origin - 28):origin].mean(1, keepdims=True), h, axis=1)


def f_snaive(Y, origin, h, dates):
    out = np.zeros((Y.shape[0], h))
    for k in range(h):
        t = origin + k
        j0 = k // 7 + 1                       # first whole week back that is already observed
        idx = [t - 7 * j for j in range(j0, j0 + 4) if t - 7 * j >= 0]
        out[:, k] = Y[:, idx].mean(1)
    return out


def _croston_level(y, alpha=0.1):
    nz = np.flatnonzero(y > 0)
    if len(nz) == 0:
        return 0.0, 1.0
    z, p, q = y[nz[0]], float(nz[0] + 1), 1
    for t in range(nz[0] + 1, len(y)):
        if y[t] > 0:
            z += alpha * (y[t] - z)
            p += alpha * (q - p)
            q = 1
        else:
            q += 1
    return z, p


def f_croston(Y, origin, h, dates=None, sba=False):
    out = np.zeros((Y.shape[0], h))
    for i in range(Y.shape[0]):
        z, p = _croston_level(Y[i, max(0, origin - 365):origin])
        f = z / p
        out[i, :] = f * (1 - 0.05) if sba else f      # SBA factor (1 - alpha/2), alpha = 0.1
    return out


# ----------------------------------------------------------------- features
def _scale(Yh, t):
    lo = max(0, t - C.SCALE_WINDOW)
    return np.maximum(Yh[:, lo:t].mean(1), 0.05)


def _calendar(date):
    dow = np.zeros(7)
    dow[date.dayofweek] = 1
    m = 2 * np.pi * (date.month - 1) / 12
    return np.concatenate([dow, [np.sin(m), np.cos(m)]])


def _features(Yh, t, scale, date):
    n = Yh.shape[0]
    cols = [Yh[:, t - l] / scale for l in C.LAGS]
    w7, w28 = Yh[:, t - 7:t], Yh[:, t - 28:t]
    cols += [w7.mean(1) / scale, w28.mean(1) / scale, w7.std(1) / scale,
             (w28 == 0).mean(1), np.log1p(scale)]
    X = np.column_stack(cols)
    return np.hstack([X, np.tile(_calendar(date), (n, 1))])


def build_training(Y, SO, dates, end):
    """Rows for every series and every day t in [28, end)."""
    Xs, ys = [], []
    for t in range(28, end):
        sc = _scale(Y, t)
        keep = SO[:, t] == 0
        Xs.append(_features(Y, t, sc, dates[t])[keep])
        ys.append((Y[:, t] / sc)[keep])
    return np.vstack(Xs), np.concatenate(ys)


def available_learners(log=lambda *a: None):
    """LEARNERS minus xgb when xgboost is not installed (recorded in model_card.json, never silent)."""
    try:
        import xgboost  # noqa: F401
        return tuple(LEARNERS)
    except ImportError:
        log("  WARNING: xgboost not installed, training without it (pip install xgboost)")
        return tuple(n for n in LEARNERS if n != "xgb")


def make_regressor(name, seed=0):
    if name == "ridge":
        from sklearn.linear_model import Ridge
        return Ridge(alpha=1.0)
    if name == "rf":
        from sklearn.ensemble import RandomForestRegressor
        return RandomForestRegressor(n_estimators=60, min_samples_leaf=8, max_features=0.6, n_jobs=2, random_state=seed)
    if name == "xgb":
        from xgboost import XGBRegressor
        return XGBRegressor(n_estimators=300, max_depth=5, learning_rate=0.05, subsample=0.8,
                            colsample_bytree=0.8, n_jobs=2, random_state=seed, verbosity=0)
    raise ValueError(name)


def f_regressor(model, Y, origin, h, dates, full_dates):
    """Recursive daily forecast: each prediction becomes the next day's lag."""
    n = Y.shape[0]
    Yext = np.concatenate([Y[:, :origin], np.zeros((n, h))], axis=1)
    sc = _scale(Yext, origin)
    out = np.zeros((n, h))
    for k in range(h):
        t = origin + k
        date = full_dates[origin] + pd.Timedelta(days=k)
        pred = np.maximum(model.predict(_features(Yext, t, sc, date)) * sc, 0)
        Yext[:, t] = pred
        out[:, k] = pred
    return out


# ----------------------------------------------------------------- LSTM
WIN = 28


def _seq_inputs(Yh, t, scale, dates_idx):
    """Window of [scaled sales, sin(dow), cos(dow)] for days t-28 .. t-1 -> [n, 28, 3]."""
    n = Yh.shape[0]
    w = Yh[:, t - WIN:t] / scale[:, None]
    ang = 2 * np.pi * dates_idx[t - WIN:t] / 7.0
    cal = np.stack([np.sin(ang), np.cos(ang)], axis=1)
    return np.concatenate([w[:, :, None], np.broadcast_to(cal, (n, WIN, 2))], axis=2)


def _build_lstm_net(hidden=32):
    import torch.nn as nn

    class Net(nn.Module):
        def __init__(self):
            super().__init__()
            self.lstm = nn.LSTM(3, hidden, batch_first=True)
            self.out = nn.Linear(hidden, 1)

        def forward(self, x):
            o, _ = self.lstm(x)
            return self.out(o[:, -1, :]).squeeze(-1)
    return Net()


def train_lstm(Y, SO, dates, end, epochs=12, seed=0):
    import torch
    torch.manual_seed(seed)
    torch.set_num_threads(2)
    dow = np.asarray(dates.dayofweek, dtype=float)
    Xs, ys = [], []
    for t in range(WIN, end):
        sc = _scale(Y, t)
        keep = SO[:, t] == 0
        Xs.append(_seq_inputs(Y, t, sc, dow)[keep])
        ys.append((Y[:, t] / sc)[keep])
    X = torch.tensor(np.concatenate(Xs), dtype=torch.float32)
    y = torch.tensor(np.concatenate(ys), dtype=torch.float32).clamp(max=8.0)
    net = _build_lstm_net()
    opt = torch.optim.Adam(net.parameters(), lr=3e-3)
    loss_fn = torch.nn.HuberLoss(delta=1.0)
    n = len(X)
    for _ in range(epochs):
        perm = torch.randperm(n)
        for i in range(0, n, 256):
            b = perm[i:i + 256]
            opt.zero_grad()
            loss_fn(net(X[b]), y[b]).backward()
            opt.step()
    return {k: v.detach().numpy() for k, v in net.state_dict().items()}


def f_lstm(state, Y, origin, h, dates, full_dates):
    import torch
    net = _build_lstm_net()
    net.load_state_dict({k: torch.tensor(v) for k, v in state.items()})
    net.eval()
    n = Y.shape[0]
    Yext = np.concatenate([Y[:, :origin], np.zeros((n, h))], axis=1)
    sc = _scale(Yext, origin)
    dow = np.asarray(full_dates[:origin + h].dayofweek, dtype=float)
    out = np.zeros((n, h))
    with torch.no_grad():
        for k in range(h):
            t = origin + k
            x = torch.tensor(_seq_inputs(Yext, t, sc, dow), dtype=torch.float32)
            pred = np.maximum(net(x).numpy() * sc, 0)
            Yext[:, t] = pred
            out[:, k] = pred
    return out


# ----------------------------------------------------------------- orchestration
def _all_forecasts(models, Y, origin, h, dates, names):
    out = {}
    for nm in names:
        if nm == "ma28":
            out[nm] = f_ma28(Y, origin, h)
        elif nm == "snaive":
            out[nm] = f_snaive(Y, origin, h, dates)
        elif nm == "croston":
            out[nm] = f_croston(Y, origin, h)
        elif nm == "sba":
            out[nm] = f_croston(Y, origin, h, sba=True)
        elif nm in LEARNERS:
            out[nm] = f_regressor(models[nm], Y, origin, h, dates, dates)
        elif nm == "lstm":
            out[nm] = f_lstm(models["lstm"], Y, origin, h, dates, dates)
    if "lstm" in out and "xgb" in out:
        a = models.get("alpha", 0.5)
        out["hybrid"] = a * out["lstm"] + (1 - a) * out["xgb"]
    return out


def train_and_select(sales: pd.DataFrame, out_dir: str | None = None, use_lstm: bool = True,
                     horizon: int = 30, verbose: bool = True, data_source: str = "unspecified",
                     val_windows: int = 2):
    """Train every model, compare on rolling origins, pick a champion per demand class.

    Split (T = last day, h = horizon): the untouched test origin is T-h. Before it come `val_windows`
    validation origins spaced h days apart (default 2: T-90 and T-60, as in v0.1); models are fitted on
    days before the first one. More validation windows make the champion choice less noisy, which matters
    when there are only a handful of series. The saved models are then refitted on all data.
    Returns the bundle dict (also saved to out_dir/model.joblib with model_card.json
    and model_metrics.csv).
    """
    ids, dates, Y, SO = to_matrix(sales)
    T = Y.shape[1]
    assert T >= 300, "need at least ~10 months of daily history"
    log = (lambda *a: print(*a, flush=True)) if verbose else (lambda *a: None)
    t0 = time.time()
    split = T - horizon * (val_windows + 1)
    classes = np.array([str(classify_demand(Y[i, :split])) for i in range(len(ids))], dtype=object)

    models = {}
    learners = available_learners(log)
    X, y = build_training(Y, SO, dates, split)
    for nm in learners:
        models[nm] = make_regressor(nm).fit(X, y)
        log(f"  fitted {nm} ({time.time() - t0:.0f}s)")
    names = list(BASELINES) + list(learners)
    if use_lstm:
        models["lstm"] = train_lstm(Y, SO, dates, split)
        names.append("lstm")
        log(f"  fitted lstm ({time.time() - t0:.0f}s)")

    val_origins, test_origin = [split + horizon * k for k in range(val_windows)], T - horizon
    # blend weight from validation RMSE (inverse squared recent RMSE)
    use_hybrid = use_lstm and "xgb" in learners      # the hybrid blends LSTM with XGBoost
    if use_hybrid:
        err = {"lstm": [], "xgb": []}
        for o in val_origins:
            f = _all_forecasts(models, Y, o, horizon, dates, ["lstm", "xgb"])
            for k in err:
                err[k].append(((Y[:, o:o + horizon] - f[k]) ** 2).ravel())
        r = {k: float(np.sqrt(np.concatenate(v).mean())) for k, v in err.items()}
        models["alpha"] = float(r["xgb"] ** 2 / (r["lstm"] ** 2 + r["xgb"] ** 2))
        names.append("hybrid")
        log(f"  hybrid weight on LSTM alpha = {models['alpha']:.2f}")

    def run(origins):
        res = {nm: [] for nm in names}
        acts = []
        for o in origins:
            f = _all_forecasts(models, Y, o, horizon, dates, names)
            acts.append(Y[:, o:o + horizon])
            for nm in names:
                res[nm].append(f[nm])
        return {nm: np.concatenate(v, axis=1) for nm, v in res.items()}, np.concatenate(acts, axis=1)

    val_pred, val_act = run(val_origins)
    test_pred, test_act = run([test_origin])

    rows, champion = [], {}
    cls_list = sorted(set(str(c) for c in classes))
    for cls in cls_list:
        sel = classes == cls
        scores = {nm: wape_7d(val_act[sel], val_pred[nm][sel]) for nm in names}
        champion[cls] = min(scores, key=scores.get)
    for scope, mask in [("all", np.ones(len(ids), bool))] + [(c, classes == c) for c in cls_list]:
        for nm in names:
            for split_name, P, A in (("validation", val_pred, val_act), ("test", test_pred, test_act)):
                m = metrics(A[mask], P[nm][mask])
                m["wape_7d"] = wape_7d(A[mask], P[nm][mask])
                rows.append(dict(scope=scope, split=split_name, model=nm, n_series=int(mask.sum()), **m))
    mdf = pd.DataFrame(rows)

    # residual spread per medicine from the champion's validation errors (daily)
    resid = {}
    for i, mid in enumerate(ids):
        p = val_pred[champion[classes[i]]][i]
        resid[int(mid)] = float(np.std(val_act[i] - p))

    # refit learned models on all data for production
    log("  refitting on all data ...")
    X, y = build_training(Y, SO, dates, T)
    final = {}
    for nm in learners:
        final[nm] = make_regressor(nm).fit(X, y)
    if use_lstm:
        final["lstm"] = train_lstm(Y, SO, dates, T)
        if use_hybrid:
            final["alpha"] = models["alpha"]

    version = time.strftime("v%Y%m%d-%H%M%S")
    bundle = dict(version=version, trained_through=str(dates[-1].date()), medicine_ids=[int(i) for i in ids],
                  classes={int(i): c for i, c in zip(ids, classes)}, champion=champion,
                  resid_std=resid, models=final, metrics=mdf, use_lstm=use_lstm)
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
        joblib.dump(bundle, os.path.join(out_dir, "model.joblib"))
        mdf.assign(model_version=version).to_csv(os.path.join(out_dir, "model_metrics.csv"), index=False)
        base = mdf[(mdf.scope == "all") & (mdf.split == "test")].set_index("model")
        card = dict(model_version=version, trained_through=bundle["trained_through"],
                    n_medicines=len(ids), demand_classes=pd.Series(classes).value_counts().to_dict(),
                    champion_per_class=champion, test_wape_7d=base["wape_7d"].round(3).to_dict(),
                    test_wape_daily=base["wape"].round(3).to_dict(),
                    models_trained=names, data_source=data_source, validation_windows=val_windows,
                    note="Metrics are on one held-out 30-day window (see README for how noisy that is).")
        json.dump(card, open(os.path.join(out_dir, "model_card.json"), "w"), indent=2)
    return bundle


def load_bundle(path: str):
    return joblib.load(path)


def available_models(bundle: dict) -> list[str]:
    """Return all forecasting model names available in the loaded bundle."""
    models = bundle.get("models", {})
    names = list(BASELINES) + [n for n in LEARNERS if n in models]
    if bundle.get("use_lstm") and "lstm" in models:
        names.append("lstm")
        if "xgb" in models:
            names.append("hybrid")
    return names


def _single_model_forecast(bundle: dict, Y: np.ndarray, T: int, horizon: int, dates, model_name: str, precomputed: dict) -> np.ndarray:
    if model_name in ("croston", "sba"):
        return f_croston(Y, T, horizon, sba=(model_name == "sba"))
    if model_name == "snaive":
        return f_snaive(Y, T, horizon, pd.date_range(dates[0], periods=T + horizon))
    if model_name in precomputed:
        return precomputed[model_name]
    if model_name == "hybrid" and "lstm" in precomputed and "xgb" in precomputed:
        a = bundle["models"].get("alpha", 0.5)
        return a * precomputed["lstm"] + (1 - a) * precomputed["xgb"]
    return precomputed["ma28"]


def predict_model(bundle, sales: pd.DataFrame, model_name: str, horizon: int = 30, as_of: str | None = None) -> pd.DataFrame:
    """Generate daily forecasts using one explicit model for every medicine in `sales`."""
    s = sales.copy()
    if as_of:
        s = s[pd.to_datetime(s.date) <= pd.Timestamp(as_of)]
    ids, dates, Y, _ = to_matrix(s)
    T = Y.shape[1]
    models = bundle["models"]
    names = available_models(bundle)
    if model_name not in names:
        raise ValueError(f"Unknown or unavailable model: {model_name}")
    full_dates = pd.date_range(dates[0], periods=T + horizon)
    fc = _all_forecasts(models, Y, T, horizon, full_dates, [model_name])
    p_mat = fc[model_name]
    fdates = pd.date_range(dates[-1] + pd.Timedelta(days=1), periods=horizon)
    rows = []
    for i, mid in enumerate(ids):
        sig = bundle["resid_std"].get(int(mid), float(Y[i, -90:].std()))
        for k in range(horizon):
            width = C.INTERVAL_Z * sig
            rows.append(dict(
                medicine_id=int(mid),
                forecast_date=fdates[k].date().isoformat(),
                predicted_units=round(float(p_mat[i, k]), 3),
                lower=round(float(max(0, p_mat[i, k] - width)), 3),
                upper=round(float(p_mat[i, k] + width), 3),
                model_name=model_name,
                model_version=bundle["version"],
            ))
    return pd.DataFrame(rows)


def predict(bundle, sales: pd.DataFrame, horizon: int = 30, as_of: str | None = None) -> pd.DataFrame:
    """Daily forecast for every medicine in `sales`, starting the day after the last sale date.

    Returns columns: medicine_id, forecast_date, predicted_units, lower, upper, model_name, model_version.
    Medicines with >= HISTORY_MIN_DAYS of history select the best model on a recent 28-day rolling origin;
    medicines with fewer than HISTORY_MIN_DAYS of history use the 28-day average (`ma28_fallback`).
    """
    s = sales.copy()
    if as_of:
        s = s[pd.to_datetime(s.date) <= pd.Timestamp(as_of)]
    ids, dates, Y, _ = to_matrix(s)
    T = Y.shape[1]
    models = bundle["models"]
    all_names = available_models(bundle)
    full_dates = pd.date_range(dates[0], periods=T + horizon)
    fc = _all_forecasts(models, Y, T, horizon, full_dates, all_names)

    # Per-medicine recent 28-day validation (strictly <= T, zero future leak) for series with sufficient history
    val_h = 28
    val_scores: dict[str, np.ndarray] = {}
    val_act = None
    if T >= C.HISTORY_MIN_DAYS and T - val_h >= 28:
        val_origin = T - val_h
        val_act = Y[:, val_origin:T]
        val_fc = _all_forecasts(models, Y, val_origin, val_h, dates, all_names)
        val_scores = val_fc

    rows = []
    fdates = pd.date_range(dates[-1] + pd.Timedelta(days=1), periods=horizon)
    for i, mid in enumerate(ids):
        hist = int((Y[i] > 0).sum() > 0) and int(T - np.argmax(Y[i] > 0))
        if hist >= C.HISTORY_MIN_DAYS:
            if val_scores and val_act is not None:
                a_i = val_act[i:i + 1]
                best_nm = None
                best_key = None
                for cand in all_names:
                    p_i = val_scores[cand][i:i + 1]
                    w7 = wape_7d(a_i, p_i)
                    wd = metrics(a_i, p_i)["wape"]
                    key = (round(w7, 6), round(wd, 6))
                    if best_key is None or key < best_key:
                        best_key = key
                        best_nm = cand
                nm = best_nm or "sba"
            else:
                cls = bundle["classes"].get(mid) or classify_demand(Y[i])
                nm = bundle["champion"].get(cls, "sba")
            p = fc[nm][i]
            sig = bundle["resid_std"].get(int(mid), float(Y[i, -90:].std()))
        else:
            nm, p, sig = "ma28_fallback", fc["ma28"][i], float(Y[i, -90:].std())
        for k in range(horizon):
            width = C.INTERVAL_Z * sig
            rows.append(dict(medicine_id=int(mid), forecast_date=fdates[k].date().isoformat(),
                             predicted_units=round(float(p[k]), 3), lower=round(float(max(0, p[k] - width)), 3),
                             upper=round(float(p[k] + width), 3), model_name=nm, model_version=bundle["version"]))
    return pd.DataFrame(rows)


def forecast_summary(fc: pd.DataFrame, bundle=None, horizons=C.HORIZONS) -> pd.DataFrame:
    """7-day and 30-day totals with an 80 % range (range grows with sqrt of days)."""
    rows = []
    for mid, g in fc.groupby("medicine_id"):
        g = g.sort_values("forecast_date")
        sig = float(((g.upper - g.lower) / (2 * C.INTERVAL_Z)).iloc[0])
        for h in horizons:
            tot = float(g.predicted_units.head(h).sum())
            w = C.INTERVAL_Z * sig * np.sqrt(h)
            rows.append(dict(medicine_id=int(mid), horizon_days=h, predicted_units=round(tot, 2),
                             lower=round(max(0, tot - w), 2), upper=round(tot + w, 2),
                             model_name=g.model_name.iloc[0], model_version=g.model_version.iloc[0]))
    return pd.DataFrame(rows)
