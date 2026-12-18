from __future__ import annotations

from datetime import date
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from ..auth_utils import get_current_user
from ..database import get_db
from ..ml_bridge import refresh_medicine_stock_recommendation
from ..models import Medicine, MedicineBatch, Purchase, User
from ..schemas import PurchaseCreate, PurchaseOut

router = APIRouter(prefix="/purchases", tags=["purchases"])


@router.get("", response_model=list[PurchaseOut])
def list_purchases(
    limit: int = 50,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    rows = (
        db.query(Purchase, Medicine.name)
        .join(Medicine, Purchase.medicine_id == Medicine.medicine_id)
        .order_by(Purchase.purchase_date.desc(), Purchase.purchase_id.desc())
        .limit(limit)
        .all()
    )
    out = []
    for p, med_name in rows:
        item = PurchaseOut.model_validate(p)
        item.medicine_name = med_name
        out.append(item)
    return out


@router.post("", response_model=PurchaseOut, status_code=status.HTTP_201_CREATED)
def record_purchase(
    payload: PurchaseCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Stock-in: creates a MedicineBatch and a Purchase record atomically in one transaction."""
    p_date = payload.purchase_date or date.today()
    try:
        med = db.query(Medicine).filter(Medicine.medicine_id == payload.medicine_id).first()
        if not med:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Medicine not found")
        if payload.expiry_date < date.today():
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                "Cannot receive already-expired stock into active inventory",
            )

        unit_cost = float(payload.unit_cost if payload.unit_cost is not None else med.cost_price)
        supplier_id = payload.supplier_id if payload.supplier_id is not None else med.supplier_id

        batch = MedicineBatch(
            medicine_id=med.medicine_id,
            supplier_id=supplier_id,
            batch_no=payload.batch_no.strip(),
            quantity=payload.quantity,
            cost_price=unit_cost,
            expiry_date=payload.expiry_date,
            received_date=p_date,
            status="active",
        )
        db.add(batch)
        db.flush()

        purchase = Purchase(
            supplier_id=supplier_id,
            medicine_id=med.medicine_id,
            batch_id=batch.batch_id,
            batch_no=batch.batch_no,
            quantity=payload.quantity,
            unit_cost=unit_cost,
            expiry_date=payload.expiry_date,
            purchase_date=p_date,
            notes=payload.notes,
            created_by=current_user.user_id,
        )
        db.add(purchase)
        db.commit()
        db.refresh(purchase)
        refresh_medicine_stock_recommendation(db, med.medicine_id)

        out = PurchaseOut.model_validate(purchase)
        out.medicine_name = med.name
        return out
    except HTTPException:
        db.rollback()
        raise
    except Exception as exc:
        db.rollback()
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, f"Purchase failed: {exc}")
