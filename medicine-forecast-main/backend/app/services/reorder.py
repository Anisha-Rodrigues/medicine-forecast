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


def send_recommendation_to_staff(
    db: Session,
    recommendation_id: int,
    user_id: int,
) -> ReorderRecommendation:
    rec = (
        db.query(ReorderRecommendation)
        .filter(ReorderRecommendation.recommendation_id == recommendation_id)
        .first()
    )
    if not rec:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Recommendation {recommendation_id} not found")
    if rec.status == "dismissed":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Cannot send a dismissed recommendation to staff")
    if rec.status == "pending":
        rec.status = "accepted"
        rec.decided_by = user_id
        rec.decided_at = datetime.utcnow()
    rec.sent_to_staff = True
    rec.sent_by = user_id
    rec.sent_at = datetime.utcnow()
    rec.staff_acknowledged = False
    rec.acknowledged_by = None
    rec.acknowledged_at = None
    db.commit()
    db.refresh(rec)
    return rec


def receive_recommendation_by_staff(
    db: Session,
    recommendation_id: int,
    user_id: int,
    staff_note: str | None = None,
) -> ReorderRecommendation:
    rec = (
        db.query(ReorderRecommendation)
        .filter(ReorderRecommendation.recommendation_id == recommendation_id)
        .first()
    )
    if not rec:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Recommendation {recommendation_id} not found")
    if not rec.sent_to_staff:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Recommendation has not been sent by the owner yet")
    rec.staff_acknowledged = True
    rec.acknowledged_by = user_id
    rec.acknowledged_at = datetime.utcnow()
    if staff_note:
        rec.staff_note = staff_note
    db.commit()
    db.refresh(rec)
    return rec
