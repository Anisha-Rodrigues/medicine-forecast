"""Rule-based reorder logic: reorder point, safety stock, order quantity capped by shelf life."""
from __future__ import annotations
import math
import numpy as np, pandas as pd
from . import config as C


def recommend_reorder(daily_forecast, resid_std_daily, stock_on_hand, on_order=0, lead_time_days=5,
                      shelf_days_on_arrival=365, z=C.SERVICE_Z, cover_days=C.COVER_DAYS) -> dict:
    """One medicine.

    daily_forecast  : array of forecast units per day (30 values from forecast.predict)
    resid_std_daily : spread of daily forecast errors (from the model bundle)
    stock_on_hand   : unexpired units in stock now
    shelf_days_on_arrival : typical days of shelf life a new delivery will have
    """
    f = np.asarray(daily_forecast, float)
    d = float(f.mean()) if len(f) else 0.0
    L = int(lead_time_days)
    demand_lt = float(f[:L].sum()) if L <= len(f) else d * L            # demand during lead time
    ss = z * float(resid_std_daily) * math.sqrt(max(L, 1))              # safety stock
    rop = demand_lt + ss                                                 # reorder point
    target = rop + d * cover_days                                        # order-up-to level
    position = stock_on_hand + on_order
    raw = max(0.0, target - position)
    cap = max(0.0, d * (shelf_days_on_arrival - L) - position)           # what can sell before it expires
    qty = min(raw, cap)
    needs = position <= rop
    return dict(avg_daily_demand=round(d, 2), reorder_point=round(rop, 1), safety_stock=round(ss, 1),
                stock_position=round(position, 1), reorder_needed=bool(needs),
                suggested_order_qty=int(math.ceil(qty)) if needs else 0,
                capped_by_shelf_life=bool(needs and raw > cap),
                days_of_cover=round(stock_on_hand / d, 1) if d > 0 else None)


def recommend_all(forecast: pd.DataFrame, bundle: dict, medicines: pd.DataFrame, stock: pd.DataFrame,
                  on_order: dict | None = None) -> pd.DataFrame:
    """medicines: medicine_id, lead_time_days, shelf_life_days. stock: medicine_id, quantity (unexpired)."""
    on_order = on_order or {}
    q = stock.groupby("medicine_id").quantity.sum().to_dict()
    rows = []
    for _, m in medicines.iterrows():
        mid = int(m.medicine_id)
        g = forecast[forecast.medicine_id == mid].sort_values("forecast_date")
        if g.empty:
            continue
        sig = float(((g.upper - g.lower) / (2 * C.INTERVAL_Z)).iloc[0])
        r = recommend_reorder(g.predicted_units.values, sig, q.get(mid, 0), on_order.get(mid, 0),
                              int(m.lead_time_days), int(m.shelf_life_days) // 2)
        rows.append(dict(medicine_id=mid, model_name=g.model_name.iloc[0], model_version=g.model_version.iloc[0], **r))
    return pd.DataFrame(rows)
