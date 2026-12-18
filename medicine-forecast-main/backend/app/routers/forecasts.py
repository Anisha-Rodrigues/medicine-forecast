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
from ..models import DemandForecast, Medicine, ModelMetric, ReorderRecommendation, Supplier, User
from ..schemas import ForecastRunRequest, ReorderDecisionOut, ReorderReceiveRequest
from ..services.reorder import (
    decide_recommendation,
    receive_recommendation_by_staff,
    send_recommendation_to_staff,
)

router = APIRouter(tags=["forecasts & recommendations"])


@router.post("/forecasts/run")
def run_forecasts(
    payload: ForecastRunRequest | None = None,
    horizon_days: int = Query(30, ge=7, le=90),
    db: Session = Depends(get_db),
    _: User = Depends(require_owner),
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
    model_name: str | None = None,
    horizon_days: int = Query(30, ge=7, le=90),
    include_history_days: int = Query(14, ge=0, le=90),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    """Return stored daily forecasts (including past days with actual_units), summary, and model-wise medicine groupings."""
    meds = {m.medicine_id: m for m in db.query(Medicine).all()}
    today = date.today()
    min_date = today - timedelta(days=include_history_days)
    max_date = today + timedelta(days=horizon_days)

    # Build model-wise medicine assignments from all future forecasts in DB
    all_future = (
        db.query(DemandForecast)
        .filter(DemandForecast.forecast_date >= today, DemandForecast.forecast_date <= max_date)
        .order_by(DemandForecast.medicine_id, DemandForecast.forecast_date)
        .all()
    )
    sales_df = load_sales_df(db)
    history_days_by_med: dict[int, int] = {}
    if not sales_df.empty:
        for mid_val, grp in sales_df.groupby("medicine_id"):
            pos = grp[grp["units_sold"] > 0]
            if not pos.empty:
                first_dt = date.fromisoformat(str(pos["date"].min()))
                last_dt = date.fromisoformat(str(sales_df["date"].max()))
                history_days_by_med[int(mid_val)] = (last_dt - first_dt).days + 1
            else:
                history_days_by_med[int(mid_val)] = 0

    bundle = get_ml_bundle()
    available_models = ml.available_models(bundle) + ["ma28_fallback"]
    model_assignments: dict[str, list[dict]] = {mname: [] for mname in available_models}

    all_by_med: dict[int, list[DemandForecast]] = {}
    for r in all_future:
        all_by_med.setdefault(r.medicine_id, []).append(r)

    for mid, mrows in sorted(all_by_med.items()):
        mrows.sort(key=lambda x: x.forecast_date)
        slice_rows = mrows[:horizon_days]
        if not slice_rows:
            continue
        assigned_model = slice_rows[0].model_name
        med_obj = meds.get(mid)
        entry = {
            "medicine_id": mid,
            "medicine_name": med_obj.name if med_obj else f"Medicine #{mid}",
            "category": med_obj.category if med_obj else None,
            "atc_code": med_obj.atc_code if med_obj else None,
            "predicted_units": round(sum(x.predicted_units for x in slice_rows), 2),
            "horizon_days": len(slice_rows),
            "history_days": history_days_by_med.get(mid, 0),
            "model_name": assigned_model,
        }
        model_assignments.setdefault(assigned_model, []).append(entry)

    q = db.query(DemandForecast)
    if medicine_id is not None:
        q = q.filter(DemandForecast.medicine_id == medicine_id)
    if model_name is not None:
        q = q.filter(DemandForecast.model_name == model_name)

    rows = (
        q.filter(DemandForecast.forecast_date >= min_date, DemandForecast.forecast_date <= max_date)
        .order_by(DemandForecast.medicine_id, DemandForecast.forecast_date)
        .all()
    )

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
                "history_days": history_days_by_med.get(mid, 0),
            }
        )

    return {
        "horizon_days": horizon_days,
        "available_models": available_models,
        "model_assignments": model_assignments,
        "summary": summary,
        "daily": daily_records,
        "recent_actuals": recent_actuals,
    }


@router.get("/forecasts/compare")
def compare_models_for_medicine(
    medicine_id: int = Query(...),
    horizon_days: int = Query(30, ge=7, le=90),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    """Compare all implemented ML models on a single medicine's historical DB sales."""
    med = db.query(Medicine).filter(Medicine.medicine_id == medicine_id).first()
    if not med:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Medicine not found")
    sales_df = load_sales_df(db)
    med_sales = sales_df[sales_df["medicine_id"] == medicine_id] if not sales_df.empty else sales_df
    if med_sales.empty:
        return {"medicine_id": medicine_id, "medicine_name": med.name, "models": {}, "totals": {}}

    bundle = get_ml_bundle()
    model_names = ml.available_models(bundle)
    series_by_model = {}
    totals = {}
    for mname in model_names:
        fc = ml.predict_model(bundle, med_sales, model_name=mname, horizon=horizon_days)
        series_by_model[mname] = [
            {
                "forecast_date": r["forecast_date"],
                "predicted_units": r["predicted_units"],
                "lower": r["lower"],
                "upper": r["upper"],
            }
            for r in fc.to_dict("records")
        ]
        totals[mname] = round(float(fc["predicted_units"].sum()), 2)

    return {
        "medicine_id": medicine_id,
        "medicine_name": med.name,
        "horizon_days": horizon_days,
        "models": series_by_model,
        "totals": totals,
    }


@router.get("/recommendations")
def list_recommendations(
    only_needed: bool = Query(False),
    sent_only: bool = Query(False),
    status_filter: str | None = Query(None, alias="status"),
    refresh: bool = Query(False),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    """Return stored reorder_recommendations (optionally recomputing via ml.recommend_all)."""
    if refresh or db.query(ReorderRecommendation).count() == 0:
        generate_and_store_recommendations(db)

    meds = {m.medicine_id: m for m in db.query(Medicine).all()}
    sups = {s.supplier_id: s for s in db.query(Supplier).all()}
    q = db.query(ReorderRecommendation)
    if only_needed:
        q = q.filter(ReorderRecommendation.reorder_needed.is_(True))
    if sent_only:
        q = q.filter(ReorderRecommendation.sent_to_staff.is_(True))
    if status_filter:
        q = q.filter(ReorderRecommendation.status == status_filter)
    rows = q.order_by(
        ReorderRecommendation.sent_to_staff.desc(),
        ReorderRecommendation.reorder_needed.desc(),
        ReorderRecommendation.suggested_order_qty.desc(),
        ReorderRecommendation.medicine_id,
    ).all()

    out = []
    for r in rows:
        med = meds.get(r.medicine_id)
        sup = sups.get(med.supplier_id) if med and med.supplier_id else None
        out.append(
            {
                "recommendation_id": r.recommendation_id,
                "medicine_id": r.medicine_id,
                "medicine_name": med.name if med else f"Medicine #{r.medicine_id}",
                "category": med.category if med else None,
                "supplier_name": sup.name if sup else None,
                "supplier_phone": sup.phone if sup else None,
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
                "sent_to_staff": bool(r.sent_to_staff),
                "sent_at": r.sent_at.isoformat() if r.sent_at else None,
                "staff_acknowledged": bool(r.staff_acknowledged),
                "acknowledged_at": r.acknowledged_at.isoformat() if r.acknowledged_at else None,
                "staff_note": r.staff_note,
            }
        )
    return out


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
        sent_to_staff=bool(rec.sent_to_staff),
        sent_at=rec.sent_at,
        staff_acknowledged=bool(rec.staff_acknowledged),
        acknowledged_at=rec.acknowledged_at,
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
        sent_to_staff=bool(rec.sent_to_staff),
        sent_at=rec.sent_at,
        staff_acknowledged=bool(rec.staff_acknowledged),
        acknowledged_at=rec.acknowledged_at,
    )


@router.post("/recommendations/{recommendation_id}/send", response_model=ReorderDecisionOut)
def send_recommendation(
    recommendation_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_owner),
):
    """Owner sends accepted reorder advice to Staff."""
    rec = send_recommendation_to_staff(db, recommendation_id, current_user.user_id)
    return ReorderDecisionOut(
        recommendation_id=rec.recommendation_id,
        medicine_id=rec.medicine_id,
        status=rec.status,
        decided_at=rec.decided_at,
        sent_to_staff=bool(rec.sent_to_staff),
        sent_at=rec.sent_at,
        staff_acknowledged=bool(rec.staff_acknowledged),
        acknowledged_at=rec.acknowledged_at,
    )


@router.post("/recommendations/{recommendation_id}/receive", response_model=ReorderDecisionOut)
def receive_recommendation(
    recommendation_id: int,
    payload: ReorderReceiveRequest | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Staff acknowledges receipt of owner-sent reorder advice."""
    rec = receive_recommendation_by_staff(
        db,
        recommendation_id,
        current_user.user_id,
        staff_note=payload.staff_note if payload else None,
    )
    return ReorderDecisionOut(
        recommendation_id=rec.recommendation_id,
        medicine_id=rec.medicine_id,
        status=rec.status,
        decided_at=rec.decided_at,
        sent_to_staff=bool(rec.sent_to_staff),
        sent_at=rec.sent_at,
        staff_acknowledged=bool(rec.staff_acknowledged),
        acknowledged_at=rec.acknowledged_at,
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
