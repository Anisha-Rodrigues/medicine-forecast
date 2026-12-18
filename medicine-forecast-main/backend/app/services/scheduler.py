from __future__ import annotations

import logging
from datetime import date
from apscheduler.schedulers.background import BackgroundScheduler

from ..database import SessionLocal
from ..ml_bridge import (
    backfill_actual_units,
    generate_and_store_recommendations,
    run_and_store_forecasts,
)
from ..models import MedicineBatch

logger = logging.getLogger(__name__)
_scheduler: BackgroundScheduler | None = None


def run_nightly_job() -> dict:
    """Flag expired batches, backfill actuals, refresh forecasts and reorder advice."""
    db = SessionLocal()
    try:
        today = date.today()
        expired_count = (
            db.query(MedicineBatch)
            .filter(MedicineBatch.status == "active", MedicineBatch.expiry_date < today)
            .update({"status": "expired"}, synchronize_session=False)
        )
        db.commit()

        backfilled = backfill_actual_units(db, today=today)
        fc_df, _ = run_and_store_forecasts(db, horizon_days=30)
        rec_df = generate_and_store_recommendations(db, fc_df=fc_df, today_str=today.isoformat())
        result = {
            "expired_flagged": int(expired_count),
            "actuals_backfilled": int(backfilled),
            "forecast_rows": int(len(fc_df)) if fc_df is not None else 0,
            "recommendation_rows": int(len(rec_df)) if rec_df is not None else 0,
        }
        logger.info("Nightly ML & expiry job completed: %s", result)
        return result
    except Exception:
        logger.exception("Nightly ML & expiry job failed")
        return {"error": "nightly job failed"}
    finally:
        db.close()


def start_scheduler() -> None:
    global _scheduler
    if _scheduler is not None and _scheduler.running:
        return
    _scheduler = BackgroundScheduler()
    _scheduler.add_job(run_nightly_job, "cron", hour=2, minute=0, id="medelex_nightly_job", replace_existing=True)
    _scheduler.start()


def stop_scheduler() -> None:
    global _scheduler
    if _scheduler is not None and _scheduler.running:
        _scheduler.shutdown(wait=False)
        _scheduler = None
