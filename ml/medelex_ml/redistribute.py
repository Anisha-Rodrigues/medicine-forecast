"""Stock redistribution between pharmacies (paper module 3). Suggestions only - a pharmacist approves."""
from __future__ import annotations
import pandas as pd
from . import config as C


def suggest_transfers(at_risk: pd.DataFrame, needs: pd.DataFrame, distance_km: dict,
                      min_shelf_on_arrival: int = C.MIN_SHELF_ON_ARRIVAL, transit_days: int = 1,
                      cost_per_km: float = 0.5, cold_chain_ids=()) -> pd.DataFrame:
    """at_risk: from_pharmacy, medicine_id, batch_id, units_at_risk, days_left
    needs   : to_pharmacy, medicine_id, shortfall   (expected demand before expiry minus stock in hand)
    distance_km: {(from, to): km}
    Rules: never expired, enough shelf life on arrival, no cold-chain items, transfer <= min(surplus, shortfall),
    nearest pharmacy first.
    """
    rows, remaining = [], needs.set_index(["to_pharmacy", "medicine_id"]).shortfall.to_dict()
    for _, s in at_risk.sort_values("days_left").iterrows():
        if s.medicine_id in cold_chain_ids or s.units_at_risk <= 0:
            continue
        if s.days_left - transit_days < min_shelf_on_arrival:
            continue
        left = int(s.units_at_risk)
        cands = [(distance_km.get((s.from_pharmacy, to), 1e9), to) for (to, mid) in remaining if mid == s.medicine_id]
        for km, to in sorted(cands):
            need = int(remaining[(to, s.medicine_id)])
            if left <= 0:
                break
            if need <= 0 or km >= 1e9:
                continue
            x = min(left, need)
            rows.append(dict(from_pharmacy=s.from_pharmacy, to_pharmacy=to, medicine_id=int(s.medicine_id),
                             batch_id=int(s.batch_id), units=x, distance_km=km,
                             est_transport_cost=round(km * cost_per_km, 2), status="pending_approval"))
            remaining[(to, s.medicine_id)] -= x
            left -= x
    return pd.DataFrame(rows, columns=["from_pharmacy", "to_pharmacy", "medicine_id", "batch_id", "units",
                                       "distance_km", "est_transport_cost", "status"])
