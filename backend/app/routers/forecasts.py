from __future__ import annotations

from datetime import date, timedelta
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from ..auth_utils import get_current_user, require_owner
from ..database import get_db
from ..ml_bridge import (
    generate_and_store_recommendations,
    get_ml_bundle,
    get_model_card,
    load_sales_df,
    ml,
    run_and_store_forecasts,
    sync_model_metrics_from_csv,
)
from ..models import DemandForecast, Medicine, ModelMetric, ReorderRecommendation, User
from ..schemas import ForecastRunRequest, ReorderDecisionOut
from ..services.reorder import decide_recommendation

router = APIRouter(tags=["forecasts & recommendations"])


@router.post("/forecasts/run")
def run_forecasts(
    payload: ForecastRunRequest | None = None,
    horizon_days: int = Query(30, ge=7, le=90),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    """Run ml.predict() from DB sales, store in demand_forecasts, and optionally refresh reorder_recommendations."""
    req_horizon = payload.horizon_days if payload else horizon_days
    as_of = payload.as_of if payload else None
    refresh_rec = payload.refresh_recommendations if payload else True

    fc_df, summary_df = run_and_store_forecasts(db, horizon_days=req_horizon, as_of=as_of)
    if fc_df.empty:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "No sales history found in database")

    rec_count = 0
    if refresh_rec:
        rec_df = generate_and_store_recommendations(db, fc_df=fc_df)
        rec_count = len(rec_df)

    bundle = get_ml_bundle()
    return {
        "model_version": bundle["version"],
        "horizon_days": req_horizon,
        "forecast_rows_stored": len(fc_df),
        "recommendations_updated": rec_count,
        "summary": summary_df.to_dict("records"),
    }


@router.get("/forecasts")
def get_forecasts(
    medicine_id: int | None = None,
    horizon_days: int = Query(30, ge=7, le=90),
    include_history_days: int = Query(14, ge=0, le=90),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    """Return stored daily forecasts (including past days with actual_units) + 7/30-day summary."""
    meds = {m.medicine_id: m for m in db.query(Medicine).all()}
    q = db.query(DemandForecast)
    if medicine_id is not None:
        q = q.filter(DemandForecast.medicine_id == medicine_id)

    today = date.today()
    min_date = today - timedelta(days=include_history_days)
    max_date = today + timedelta(days=horizon_days)
    rows = (
        q.filter(DemandForecast.forecast_date >= min_date, DemandForecast.forecast_date <= max_date)
        .order_by(DemandForecast.medicine_id, DemandForecast.forecast_date)
        .all()
    )

    # Also build recent actual sales series so the chart can plot historical actuals smoothly
    sales_df = load_sales_df(db)
    recent_actuals = []
    if not sales_df.empty:
        s_filtered = sales_df
        if medicine_id is not None:
            s_filtered = s_filtered[s_filtered["medicine_id"] == medicine_id]
        cutoff_str = (today - timedelta(days=max(include_history_days, 30))).isoformat()
        s_filtered = s_filtered[s_filtered["date"] >= cutoff_str]
        recent_actuals = s_filtered.to_dict("records")

    daily_records = [
        {
            "forecast_id": r.forecast_id,
            "medicine_id": r.medicine_id,
            "medicine_name": meds[r.medicine_id].name if r.medicine_id in meds else f"Medicine #{r.medicine_id}",
            "forecast_date": r.forecast_date.isoformat(),
            "predicted_units": round(r.predicted_units, 3),
            "lower": round(r.lower, 3),
            "upper": round(r.upper, 3),
            "actual_units": round(r.actual_units, 3) if r.actual_units is not None else None,
            "model_name": r.model_name,
            "model_version": r.model_version,
        }
        for r in rows
    ]

    # Compute summary for upcoming days >= today
    future_rows = [r for r in rows if r.forecast_date >= today]
    summary = []
    by_med: dict[int, list[DemandForecast]] = {}
    for r in future_rows:
        by_med.setdefault(r.medicine_id, []).append(r)

    for mid, mrows in sorted(by_med.items()):
        mrows.sort(key=lambda x: x.forecast_date)
        slice_rows = mrows[:horizon_days]
        if not slice_rows:
            continue
        tot = sum(x.predicted_units for x in slice_rows)
        low_tot = sum(x.lower for x in slice_rows)
        up_tot = sum(x.upper for x in slice_rows)
        summary.append(
            {
                "medicine_id": mid,
                "medicine_name": meds[mid].name if mid in meds else f"Medicine #{mid}",
                "horizon_days": len(slice_rows),
                "predicted_units": round(tot, 2),
                "lower": round(low_tot, 2),
                "upper": round(up_tot, 2),
                "model_name": slice_rows[0].model_name,
                "model_version": slice_rows[0].model_version,
            }
        )

    return {
        "horizon_days": horizon_days,
        "summary": summary,
        "daily": daily_records,
        "recent_actuals": recent_actuals,
    }


@router.get("/recommendations")
def list_recommendations(
    only_needed: bool = Query(False),
    status_filter: str | None = Query(None, alias="status"),
    refresh: bool = Query(False),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    """Return stored reorder_recommendations (optionally recomputing via ml.recommend_all)."""
    if refresh or db.query(ReorderRecommendation).count() == 0:
        generate_and_store_recommendations(db)

    meds = {m.medicine_id: m for m in db.query(Medicine).all()}
    q = db.query(ReorderRecommendation)
    if only_needed:
        q = q.filter(ReorderRecommendation.reorder_needed.is_(True))
    if status_filter:
        q = q.filter(ReorderRecommendation.status == status_filter)
    rows = q.order_by(
        ReorderRecommendation.reorder_needed.desc(),
        ReorderRecommendation.suggested_order_qty.desc(),
        ReorderRecommendation.medicine_id,
    ).all()

    return [
        {
            "recommendation_id": r.recommendation_id,
            "medicine_id": r.medicine_id,
            "medicine_name": meds[r.medicine_id].name if r.medicine_id in meds else f"Medicine #{r.medicine_id}",
            "category": meds[r.medicine_id].category if r.medicine_id in meds else None,
            "avg_daily_demand": r.avg_daily_demand,
            "reorder_point": r.reorder_point,
            "safety_stock": r.safety_stock,
            "stock_position": r.stock_position,
            "reorder_needed": r.reorder_needed,
            "suggested_order_qty": r.suggested_order_qty,
            "capped_by_shelf_life": r.capped_by_shelf_life,
            "days_of_cover": r.days_of_cover,
            "model_name": r.model_name,
            "model_version": r.model_version,
            "status": r.status,
            "decided_at": r.decided_at.isoformat() if r.decided_at else None,
        }
        for r in rows
    ]


@router.post("/recommendations/{recommendation_id}/accept", response_model=ReorderDecisionOut)
def accept_recommendation(
    recommendation_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_owner),
):
    rec = decide_recommendation(db, recommendation_id, "accepted", current_user.user_id)
    return ReorderDecisionOut(
        recommendation_id=rec.recommendation_id,
        medicine_id=rec.medicine_id,
        status=rec.status,
        decided_at=rec.decided_at,
    )


@router.post("/recommendations/{recommendation_id}/dismiss", response_model=ReorderDecisionOut)
def dismiss_recommendation(
    recommendation_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_owner),
):
    rec = decide_recommendation(db, recommendation_id, "dismissed", current_user.user_id)
    return ReorderDecisionOut(
        recommendation_id=rec.recommendation_id,
        medicine_id=rec.medicine_id,
        status=rec.status,
        decided_at=rec.decided_at,
    )


@router.get("/model-metrics")
def get_model_metrics(
    scope: str = Query("all"),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    sync_model_metrics_from_csv(db)
    q = db.query(ModelMetric)
    if scope != "all_scopes":
        q = q.filter(ModelMetric.scope == scope)
    rows = q.order_by(ModelMetric.split, ModelMetric.wape_7d).all()
    return {
        "model_card": get_model_card(),
        "metrics": [
            {
                "scope": r.scope,
                "split": r.split,
                "model": r.model,
                "n_series": r.n_series,
                "mae": round(r.mae, 4),
                "rmse": round(r.rmse, 4),
                "wape": round(r.wape, 4),
                "bias": round(r.bias, 4),
                "wape_7d": round(r.wape_7d, 4),
                "model_version": r.model_version,
            }
            for r in rows
        ],
    }
