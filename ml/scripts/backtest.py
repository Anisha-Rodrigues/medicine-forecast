"""Rolling-origin backtest on the pharmacy dataset: python scripts/backtest.py [path] [--windows 12]

One 30-day test window over 8 series is very noisy, so this scores every model on many consecutive
30-day windows. Models are fitted ONCE on data before the first window (no leakage), then each window
is forecast from its own origin using only earlier days. Prints WAPE per model (daily and 7-day totals).
"""
import sys
import numpy as np, pandas as pd
sys.path.insert(0, ".")
import medelex_ml as ml
from medelex_ml import forecast as F

args = [a for a in sys.argv[1:] if not a.startswith("--")]
path = args[0] if args else "data/salesdaily.csv"
W = 12
if "--windows" in sys.argv:
    i = sys.argv.index("--windows"); W = int(sys.argv[i + 1]); args = [a for a in args if a != sys.argv[i + 1]]

_, sales = ml.load_pharmacy_dataset(path)
ids, dates, Y, SO = F.to_matrix(sales)
T, H = Y.shape[1], 30
first = T - W * H
origins = [first + k * H for k in range(W)]
learners = F.available_learners()
X, y = F.build_training(Y, SO, dates, first)
models = {nm: F.make_regressor(nm).fit(X, y) for nm in learners}
names = list(F.BASELINES) + list(learners)
print(f"{W} windows of {H} days, models fitted on data before {dates[first].date()}; series: {len(ids)}")
acc = {nm: [] for nm in names}; act = []
for o in origins:
    f = F._all_forecasts(models, Y, o, H, dates, names)
    act.append(Y[:, o:o + H])
    for nm in names:
        acc[nm].append(f[nm])
A = np.concatenate(act, axis=1)
rows = []
for nm in names:
    P = np.concatenate(acc[nm], axis=1)
    m = F.metrics(A, P)
    # 7-day WAPE computed window by window then pooled (each window is 28 usable days)
    num = den = 0.0
    for k in range(W):
        kk = (H // 7) * 7
        a = act[k][:, :kk].reshape(len(ids), -1, 7).sum(2); p = acc[nm][k][:, :kk].reshape(len(ids), -1, 7).sum(2)
        num += np.abs(a - p).sum(); den += a.sum()
    rows.append(dict(model=nm, wape_daily=round(m["wape"], 3), wape_7d=round(num / den, 3), bias=round(m["bias"], 3)))
print(pd.DataFrame(rows).sort_values("wape_7d").to_string(index=False))
