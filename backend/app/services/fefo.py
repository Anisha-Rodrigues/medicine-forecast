from __future__ import annotations

from datetime import date
from typing import Optional
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from ..ml_bridge import load_batches_df, ml
from ..models import Medicine, MedicineBatch, Sale, SaleAllocation


def execute_fefo_sale(
    db: Session,
    medicine_id: int,
    quantity: int,
    sale_date: Optional[date] = None,
    unit_price: Optional[float] = None,
    recorded_by: Optional[int] = None,
) -> dict:
    """Deduct stock FEFO-first inside a single atomic DB transaction.

    Expired batches are never allocated. If stock is insufficient, rolls back
    everything and raises HTTP 400.
    """
    if quantity <= 0:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Quantity must be greater than zero")

    effective_date = sale_date or date.today()
    today_str = effective_date.isoformat()

    try:
        med = db.query(Medicine).filter(Medicine.medicine_id == medicine_id).first()
        if not med:
            raise HTTPException(status.HTTP_404_NOT_FOUND, f"Medicine {medicine_id} not found")

        batches_df = load_batches_df(db, medicine_id=medicine_id)
        if batches_df.empty:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                f"No active batches available for {med.name}",
            )

        alloc_result = ml.fefo_allocate(batches_df, quantity, today=today_str)
        if alloc_result["short"] > 0:
            available = quantity - alloc_result["short"]
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                f"Insufficient unexpired stock for {med.name}: requested {quantity}, available {available}",
            )

        price = float(unit_price if unit_price is not None else med.selling_price)
        sale = Sale(
            date=effective_date,
            medicine_id=medicine_id,
            units_sold=float(quantity),
            stockout=0,
            unit_price=price,
            total_amount=round(price * quantity, 2),
            recorded_by=recorded_by,
        )
        db.add(sale)
        db.flush()  # obtain sale_id before creating allocations

        alloc_details = []
        for item in alloc_result["allocations"]:
            bid = int(item["batch_id"])
            take = int(item["take"])
            batch = (
                db.query(MedicineBatch)
                .filter(MedicineBatch.batch_id == bid)
                .first()
            )
            if not batch or batch.quantity < take or batch.expiry_date < effective_date:
                raise HTTPException(
                    status.HTTP_409_CONFLICT,
                    f"Batch {bid} changed concurrently or expired; sale aborted",
                )
            batch.quantity -= take
            db.add(
                SaleAllocation(
                    sale_id=sale.sale_id,
                    batch_id=batch.batch_id,
                    quantity_taken=take,
                )
            )
            alloc_details.append(
                {
                    "batch_id": batch.batch_id,
                    "batch_no": batch.batch_no,
                    "expiry_date": batch.expiry_date,
                    "take": take,
                }
            )

        db.commit()
        db.refresh(sale)

        parts = [f"{a['take']} from batch {a['batch_no']}" for a in alloc_details]
        msg = f"Sale saved. {quantity} units taken ({', '.join(parts)})."
        return {
            "sale_id": sale.sale_id,
            "medicine_id": med.medicine_id,
            "medicine_name": med.name,
            "date": sale.date,
            "units_sold": sale.units_sold,
            "unit_price": sale.unit_price,
            "total_amount": sale.total_amount,
            "allocations": alloc_details,
            "message": msg,
        }
    except HTTPException:
        db.rollback()
        raise
    except Exception as exc:
        db.rollback()
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, f"Sale transaction failed: {exc}")
