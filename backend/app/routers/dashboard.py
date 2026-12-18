from __future__ import annotations

from datetime import date, timedelta
from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..auth_utils import get_current_user
from ..database import get_db
from ..ml_bridge import get_model_card
from ..models import (
    ExpiryAction,
    Medicine,
    MedicineBatch,
    ModelMetric,
    ReorderRecommendation,
    Sale,
    User,
)

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("")
def get_dashboard(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Return KPIs, expiry risk bands, replenishment list, model score, and profit impact figures."""
    today = date.today()
    in_90_days = today + timedelta(days=90)
    month_start = today.replace(day=1)

    med_map = {m.medicine_id: m for m in db.query(Medicine).all()}
    batches = db.query(MedicineBatch).filter(MedicineBatch.quantity > 0).all()

    total_stock_units = 0
    current_total_stock_value = 0.0
    expiry_90d_value = 0.0
    expiry_counts = {"red": 0, "amber": 0, "yellow": 0, "expired": 0, "ok": 0}
    expired_batch_value_by_month: dict[str, float] = {}

    for b in batches:
        val = float(b.quantity) * float(b.cost_price)
        days_left = (b.expiry_date - today).days
        if b.status == "active" and days_left >= 0:
            total_stock_units += b.quantity
            current_total_stock_value += val
            if days_left <= 30:
                expiry_counts["red"] += 1
                expiry_90d_value += val
            elif days_left <= 60:
                expiry_counts["amber"] += 1
                expiry_90d_value += val
            elif days_left <= 90:
                expiry_counts["yellow"] += 1
                expiry_90d_value += val
            else:
                expiry_counts["ok"] += 1
        elif b.status == "expired" or days_left < 0:
            expiry_counts["expired"] += 1
            ym = b.expiry_date.strftime("%Y-%m")
            expired_batch_value_by_month[ym] = expired_batch_value_by_month.get(ym, 0.0) + val

    # Value of expired & returned stock by month (from expiry_actions + un-actioned expired batches)
    actions = db.query(ExpiryAction).all()
    action_value_by_month: dict[str, dict[str, float]] = {}
    this_month_expired_returned_value = 0.0
    for a in actions:
        ym = a.action_date.strftime("%Y-%m")
        entry = action_value_by_month.setdefault(ym, {"returned": 0.0, "disposed": 0.0, "expired_on_shelf": 0.0})
        if a.action_type == "returned":
            entry["returned"] += float(a.total_value)
        else:
            entry["disposed"] += float(a.total_value)
        if a.action_date >= month_start:
            this_month_expired_returned_value += float(a.total_value)

    for ym, val in expired_batch_value_by_month.items():
        entry = action_value_by_month.setdefault(ym, {"returned": 0.0, "disposed": 0.0, "expired_on_shelf": 0.0})
        entry["expired_on_shelf"] += val
        if ym == today.strftime("%Y-%m"):
            this_month_expired_returned_value += val

    monthly_expired_returned = [
        {
            "month": ym,
            "returned_value": round(v["returned"], 2),
            "disposed_value": round(v["disposed"], 2),
            "expired_on_shelf_value": round(v["expired_on_shelf"], 2),
            "total_value": round(v["returned"] + v["disposed"] + v["expired_on_shelf"], 2),
        }
        for ym, v in sorted(action_value_by_month.items())
    ]

    # Recent 7-day sales revenue & units
    seven_days_ago = today - timedelta(days=7)
    sales_7d = (
        db.query(
            func.coalesce(func.sum(Sale.units_sold), 0.0),
            func.coalesce(func.sum(Sale.total_amount), 0.0),
        )
        .filter(Sale.date >= seven_days_ago)
        .first()
    )

    # Replenishment list
    recs = (
        db.query(ReorderRecommendation)
        .filter(ReorderRecommendation.reorder_needed.is_(True))
        .order_by(ReorderRecommendation.suggested_order_qty.desc())
        .limit(10)
        .all()
    )
    replenishment_list = [
        {
            "recommendation_id": r.recommendation_id,
            "medicine_id": r.medicine_id,
            "medicine_name": med_map[r.medicine_id].name if r.medicine_id in med_map else f"Medicine #{r.medicine_id}",
            "stock_position": r.stock_position,
            "reorder_point": r.reorder_point,
            "suggested_order_qty": r.suggested_order_qty,
            "days_of_cover": r.days_of_cover,
            "status": r.status,
        }
        for r in recs
    ]

    # Model score summary
    card = get_model_card()
    best_metric = (
        db.query(ModelMetric)
        .filter(ModelMetric.scope == "all", ModelMetric.split == "validation")
        .order_by(ModelMetric.wape_7d)
        .first()
    )

    kpis = {
        "total_medicines": len(med_map),
        "total_unexpired_units": total_stock_units,
        "reorder_needed_count": db.query(ReorderRecommendation)
        .filter(ReorderRecommendation.reorder_needed.is_(True), ReorderRecommendation.status == "pending")
        .count(),
    }
    resp = {
        "kpis": kpis,
        "expiry_risk": expiry_counts,
        "replenishment_list": replenishment_list,
    }
    if current_user.role == "owner":
        kpis["sales_units_7d"] = round(float(sales_7d[0] or 0.0), 1)
        kpis["sales_revenue_7d"] = round(float(sales_7d[1] or 0.0), 2)
        resp["profit_impact"] = {
            "stock_expiring_90d_value": round(expiry_90d_value, 2),
            "expired_and_returned_this_month_value": round(this_month_expired_returned_value, 2),
            "expired_and_returned_by_month": monthly_expired_returned,
            "current_total_stock_value": round(current_total_stock_value, 2),
        }
        resp["model_score"] = {
            "model_version": card.get("model_version"),
            "trained_through": card.get("trained_through"),
            "champion_per_class": card.get("champion_per_class", {}),
            "best_validation_wape_7d": round(best_metric.wape_7d, 3) if best_metric else None,
            "best_validation_model": best_metric.model if best_metric else None,
        }
    return resp
