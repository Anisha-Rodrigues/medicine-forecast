from __future__ import annotations

from datetime import datetime
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from ..models import ReorderRecommendation


def decide_recommendation(
    db: Session,
    recommendation_id: int,
    decision: str,
    user_id: int,
) -> ReorderRecommendation:
    if decision not in ("accepted", "dismissed"):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Decision must be 'accepted' or 'dismissed'")

    rec = (
        db.query(ReorderRecommendation)
        .filter(ReorderRecommendation.recommendation_id == recommendation_id)
        .first()
    )
    if not rec:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Recommendation {recommendation_id} not found")

    rec.status = decision
    rec.decided_by = user_id
    rec.decided_at = datetime.utcnow()
    db.commit()
    db.refresh(rec)
    return rec
