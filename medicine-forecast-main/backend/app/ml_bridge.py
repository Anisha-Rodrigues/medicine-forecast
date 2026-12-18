from __future__ import annotations

import json
import sys
from datetime import date, datetime
from functools import lru_cache
from pathlib import Path
from typing import Optional

import pandas as pd
from sqlalchemy import func
from sqlalchemy.orm import Session

from .config import settings
from .models import (
    DemandForecast,
    Medicine,
    MedicineBatch,
    ModelMetric,
    ReorderRecommendation,
    Sale,
)

# Make the sibling ml/ package importable straight into FastAPI
_ml_dir = Path(settings.ML_PACKAGE_DIR)
if str(_ml_dir) not in sys.path:
    sys.path.insert(0, str(_ml_dir))

import medelex_ml as ml  # noqa: E402


@lru_cache(maxsize=1)
def get_ml_bundle():
    model_path = Path(settings.ML_ARTIFACTS_DIR) / "model.joblib"
    if not model_path.exists():
        raise FileNotFoundError(f"ML model bundle not found at {model_path}")
    return ml.load_bundle(str(model_path))


def get_model_card() -> dict:
    card_path = Path(settings.ML_ARTIFACTS_DIR) / "model_card.json"
    if not card_path.exists():
        return {}
    return json.loads(card_path.read_text(encoding="utf-8"))


# ---- Database-backed loaders (replaces CSV loaders from example_router.py) ----
def load_sales_df(db: Session) -> pd.DataFrame:
    """Query daily aggregated sales matching CONTRACT.md: date, medicine_id, units_sold, stockout."""
    rows = (
        db.query(
            Sale.date.label("date"),
            Sale.medicine_id.label("medicine_id"),
            func.sum(Sale.units_sold).label("units_sold"),
            func.max(Sale.stockout).label("stockout"),
        )
        .group_by(Sale.date, Sale.medicine_id)
        .order_by(Sale.date, Sale.medicine_id)
        .all()
    )
    if not rows:
        return pd.DataFrame(columns=["date", "medicine_id", "units_sold", "stockout"])
    return pd.DataFrame(
        [
            {
                "date": r.date.isoformat() if hasattr(r.date, "isoformat") else str(r.date),
                "medicine_id": int(r.medicine_id),
                "units_sold": float(r.units_sold),
                "stockout": int(r.stockout or 0),
            }
            for r in rows
        ]
    )


def load_medicines_df(db: Session) -> pd.DataFrame:
    """Query medicines matching CONTRACT.md: medicine_id, name, category, atc_code, lead_time_days, shelf_life_days, cold_chain."""
    meds = db.query(Medicine).order_by(Medicine.medicine_id).all()
    if not meds:
        return pd.DataFrame(
            columns=["medicine_id", "name", "category", "atc_code", "lead_time_days", "shelf_life_days", "cold_chain"]
        )
    return pd.DataFrame(
        [
            {
                "medicine_id": int(m.medicine_id),
                "name": m.name,
                "category": m.category,
                "atc_code": m.atc_code,
                "lead_time_days": int(m.lead_time_days),
                "shelf_life_days": int(m.shelf_life_days),
                "cold_chain": int(m.cold_chain),
            }
            for m in meds
        ]
    )


def load_batches_df(db: Session, medicine_id: Optional[int] = None) -> pd.DataFrame:
    """Query active batches with quantity > 0 matching CONTRACT.md: batch_id, medicine_id, batch_no, quantity, expiry_date."""
    q = db.query(MedicineBatch).filter(
        MedicineBatch.quantity > 0,
        MedicineBatch.status == "active",
    )
    if medicine_id is not None:
        q = q.filter(MedicineBatch.medicine_id == medicine_id)
    batches = q.order_by(MedicineBatch.expiry_date, MedicineBatch.batch_id).all()
    if not batches:
        return pd.DataFrame(
            columns=["batch_id", "medicine_id", "batch_no", "quantity", "expiry_date", "cost_price"]
        )
    return pd.DataFrame(
        [
            {
                "batch_id": int(b.batch_id),
                "medicine_id": int(b.medicine_id),
                "batch_no": b.batch_no,
                "quantity": int(b.quantity),
                "expiry_date": b.expiry_date.isoformat() if hasattr(b.expiry_date, "isoformat") else str(b.expiry_date),
                "cost_price": float(b.cost_price),
            }
            for b in batches
        ]
    )


def run_and_store_forecasts(
    db: Session,
    horizon_days: int = 30,
    as_of: Optional[str] = None,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Run ml.predict() on DB sales, upsert demand_forecasts rows, and return (fc_df, summary_df)."""
    sales_df = load_sales_df(db)
    if sales_df.empty:
        return pd.DataFrame(), pd.DataFrame()

    bundle = get_ml_bundle()
    fc_df = ml.predict(bundle, sales_df, horizon=horizon_days, as_of=as_of)

    # Upsert into demand_forecasts
    med_ids = [int(x) for x in fc_df["medicine_id"].unique()]
    fc_dates = [date.fromisoformat(d) for d in fc_df["forecast_date"].unique()]
    existing_map = {
        (row.medicine_id, row.forecast_date): row
        for row in db.query(DemandForecast)
        .filter(
            DemandForecast.medicine_id.in_(med_ids),
            DemandForecast.forecast_date.in_(fc_dates),
        )
        .all()
    }

    now = datetime.utcnow()
    for row in fc_df.itertuples(index=False):
        mid = int(row.medicine_id)
        fdate = date.fromisoformat(str(row.forecast_date))
        existing = existing_map.get((mid, fdate))
        if existing:
            existing.predicted_units = float(row.predicted_units)
            existing.lower = float(row.lower)
            existing.upper = float(row.upper)
            existing.model_name = str(row.model_name)
            existing.model_version = str(row.model_version)
            existing.created_at = now
        else:
            db.add(
                DemandForecast(
                    medicine_id=mid,
                    forecast_date=fdate,
                    predicted_units=float(row.predicted_units),
                    lower=float(row.lower),
                    upper=float(row.upper),
                    model_name=str(row.model_name),
                    model_version=str(row.model_version),
                    created_at=now,
                )
            )
    db.commit()

    summary_horizons = tuple(h for h in (7, 30) if h <= horizon_days) or (horizon_days,)
    summary_df = ml.forecast_summary(fc_df, horizons=summary_horizons)
    return fc_df, summary_df


def generate_and_store_recommendations(
    db: Session,
    fc_df: Optional[pd.DataFrame] = None,
    today_str: Optional[str] = None,
) -> pd.DataFrame:
    """Compute reorder recommendations via ml.recommend_all and store in reorder_recommendations."""
    bundle = get_ml_bundle()
    if fc_df is None or fc_df.empty:
        sales_df = load_sales_df(db)
        if sales_df.empty:
            return pd.DataFrame()
        fc_df = ml.predict(bundle, sales_df, horizon=30)

    medicines_df = load_medicines_df(db)
    if medicines_df.empty:
        return pd.DataFrame()

    batches_df = load_batches_df(db)
    if batches_df.empty:
        unexpired = pd.DataFrame(columns=["medicine_id", "quantity"])
    else:
        status_df = ml.expiry_status(batches_df, today=today_str)
        unexpired = status_df[status_df["days_left"] >= 0][["medicine_id", "quantity"]]

    rec_df = ml.recommend_all(fc_df, bundle, medicines_df, unexpired)
    if rec_df.empty:
        return rec_df

    existing_by_med = {}
    for rec in db.query(ReorderRecommendation).order_by(ReorderRecommendation.recommendation_id.desc()).all():
        existing_by_med.setdefault(rec.medicine_id, rec)

    now = datetime.utcnow()
    for row in rec_df.itertuples(index=False):
        mid = int(row.medicine_id)
        days_cover = None if pd.isna(row.days_of_cover) else float(row.days_of_cover)
        existing = existing_by_med.get(mid)
        if existing:
            existing.avg_daily_demand = float(row.avg_daily_demand)
            existing.reorder_point = float(row.reorder_point)
            existing.safety_stock = float(row.safety_stock)
            existing.stock_position = float(row.stock_position)
            existing.reorder_needed = bool(row.reorder_needed)
            existing.suggested_order_qty = int(row.suggested_order_qty)
            existing.capped_by_shelf_life = bool(row.capped_by_shelf_life)
            existing.days_of_cover = days_cover
            existing.model_name = str(row.model_name)
            existing.model_version = str(row.model_version)
            if not row.reorder_needed:
                existing.sent_to_staff = False
                existing.staff_acknowledged = False
        else:
            db.add(
                ReorderRecommendation(
                    medicine_id=mid,
                    avg_daily_demand=float(row.avg_daily_demand),
                    reorder_point=float(row.reorder_point),
                    safety_stock=float(row.safety_stock),
                    stock_position=float(row.stock_position),
                    reorder_needed=bool(row.reorder_needed),
                    suggested_order_qty=int(row.suggested_order_qty),
                    capped_by_shelf_life=bool(row.capped_by_shelf_life),
                    days_of_cover=days_cover,
                    model_name=str(row.model_name),
                    model_version=str(row.model_version),
                    status="pending",
                    created_at=now,
                )
            )
    db.commit()
    return rec_df


def refresh_medicine_stock_recommendation(db: Session, medicine_id: int) -> None:
    """Update stock_position, reorder_needed, suggested_order_qty, and days_of_cover after stock changes."""
    rec = (
        db.query(ReorderRecommendation)
        .filter(ReorderRecommendation.medicine_id == medicine_id)
        .order_by(ReorderRecommendation.recommendation_id.desc())
        .first()
    )
    if not rec:
        return
    med = db.query(Medicine).filter(Medicine.medicine_id == medicine_id).first()
    if not med:
        return
    batches_df = load_batches_df(db, medicine_id=medicine_id)
    if batches_df.empty:
        stock_qty = 0
    else:
        status_df = ml.expiry_status(batches_df)
        unexpired = status_df[status_df["days_left"] >= 0]
        stock_qty = int(unexpired["quantity"].sum()) if not unexpired.empty else 0

    d = float(rec.avg_daily_demand or 0.0)
    rop = float(rec.reorder_point or 0.0)
    needs = float(stock_qty) <= rop
    target = rop + d * 14.0
    raw = max(0.0, target - float(stock_qty))
    shelf_on_arrival = max(1, int(med.shelf_life_days) // 2)
    cap = max(0.0, d * max(0, shelf_on_arrival - int(med.lead_time_days)) - float(stock_qty))
    qty = int(-(-min(raw, cap) // 1)) if needs else 0  # math.ceil equivalent without extra import

    was_needed = bool(rec.reorder_needed)
    rec.stock_position = float(stock_qty)
    rec.reorder_needed = bool(needs)
    rec.suggested_order_qty = max(0, qty)
    rec.capped_by_shelf_life = bool(needs and raw > cap)
    rec.days_of_cover = round(stock_qty / d, 1) if d > 0 else None
    if needs and not was_needed:
        rec.status = "pending"
        rec.sent_to_staff = False
        rec.staff_acknowledged = False
    elif not needs:
        rec.sent_to_staff = False
        rec.staff_acknowledged = False
    db.commit()


def backfill_actual_units(db: Session, today: Optional[date] = None) -> int:
    """Fill actual_units on past demand_forecasts rows from daily sales totals."""
    cutoff = today or date.today()
    past_forecasts = (
        db.query(DemandForecast)
        .filter(DemandForecast.forecast_date < cutoff)
        .all()
    )
    if not past_forecasts:
        return 0

    sales_rows = (
        db.query(
            Sale.medicine_id,
            Sale.date,
            func.sum(Sale.units_sold).label("total_sold"),
        )
        .filter(Sale.date < cutoff)
        .group_by(Sale.medicine_id, Sale.date)
        .all()
    )
    sales_map = {(int(r.medicine_id), r.date): float(r.total_sold) for r in sales_rows}
    updated = 0
    for fc in past_forecasts:
        val = sales_map.get((fc.medicine_id, fc.forecast_date))
        if val is not None and fc.actual_units != val:
            fc.actual_units = val
            updated += 1
    if updated:
        db.commit()
    return updated


def sync_model_metrics_from_csv(db: Session) -> int:
    """Load artifacts/model_metrics.csv into model_metrics table if empty or new version."""
    csv_path = Path(settings.ML_ARTIFACTS_DIR) / "model_metrics.csv"
    if not csv_path.exists():
        return 0
    df = pd.read_csv(csv_path)
    if df.empty:
        return 0
    version = str(df["model_version"].iloc[0])
    exists = db.query(ModelMetric).filter(ModelMetric.model_version == version).first()
    if exists:
        return 0
    for r in df.itertuples(index=False):
        db.add(
            ModelMetric(
                scope=str(r.scope),
                split=str(r.split),
                model=str(r.model),
                n_series=int(r.n_series),
                mae=float(r.mae),
                rmse=float(r.rmse),
                wape=float(r.wape),
                bias=float(r.bias),
                wape_7d=float(r.wape_7d),
                model_version=str(r.model_version),
            )
        )
    db.commit()
    return len(df)
