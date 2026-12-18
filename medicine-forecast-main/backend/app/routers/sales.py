from __future__ import annotations

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from ..auth_utils import get_current_user
from ..database import get_db
from ..ml_bridge import refresh_medicine_stock_recommendation
from ..models import Medicine, MedicineBatch, Sale, SaleAllocation, User
from ..schemas import SaleCreate, SaleOut
from ..services.fefo import execute_fefo_sale

router = APIRouter(prefix="/sales", tags=["sales"])


@router.get("")
def list_recent_sales(
    limit: int = 50,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    rows = (
        db.query(Sale, Medicine.name)
        .join(Medicine, Sale.medicine_id == Medicine.medicine_id)
        .filter(Sale.recorded_by.isnot(None))
        .order_by(Sale.date.desc(), Sale.sale_id.desc())
        .limit(limit)
        .all()
    )
    if not rows:
        # Also include recent seeded sales if no interactive POS sales yet
        rows = (
            db.query(Sale, Medicine.name)
            .join(Medicine, Sale.medicine_id == Medicine.medicine_id)
            .order_by(Sale.date.desc(), Sale.sale_id.desc())
            .limit(limit)
            .all()
        )

    out = []
    for sale, med_name in rows:
        allocs = (
            db.query(SaleAllocation, MedicineBatch.batch_no)
            .join(MedicineBatch, SaleAllocation.batch_id == MedicineBatch.batch_id)
            .filter(SaleAllocation.sale_id == sale.sale_id)
            .all()
        )
        out.append(
            {
                "sale_id": sale.sale_id,
                "medicine_id": sale.medicine_id,
                "medicine_name": med_name,
                "date": sale.date.isoformat(),
                "units_sold": sale.units_sold,
                "unit_price": sale.unit_price,
                "total_amount": sale.total_amount,
                "allocations": [
                    {"batch_id": a.batch_id, "batch_no": bno, "take": a.quantity_taken}
                    for a, bno in allocs
                ],
            }
        )
    return out


@router.post("", response_model=SaleOut, status_code=status.HTTP_201_CREATED)
def record_sale(
    payload: SaleCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Record a pharmacy sale using FEFO (earliest-expiry-first) batch deduction."""
    result = execute_fefo_sale(
        db=db,
        medicine_id=payload.medicine_id,
        quantity=payload.quantity,
        sale_date=payload.sale_date,
        unit_price=payload.unit_price,
        recorded_by=current_user.user_id,
    )
    refresh_medicine_stock_recommendation(db, payload.medicine_id)
    return result
