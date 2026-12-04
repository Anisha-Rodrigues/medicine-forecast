from __future__ import annotations

import csv
import io
from datetime import date
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy.orm import Session

from ..auth_utils import get_current_user
from ..database import get_db
from ..ml_bridge import load_batches_df, ml
from ..models import ExpiryAction, Medicine, MedicineBatch, Purchase, User
from ..schemas import ExpiryActionRequest, ExpiryParseRequest

router = APIRouter(tags=["inventory & expiry"])


@router.get("/inventory")
def inventory_summary(
    low_stock_only: bool = Query(False),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    """Per-medicine inventory summary with unexpired stock, batch count, earliest expiry, and low-stock flag."""
    today = date.today()
    meds = db.query(Medicine).order_by(Medicine.medicine_id).all()
    batches_df = load_batches_df(db)
    status_df = ml.expiry_status(batches_df) if not batches_df.empty else None

    out = []
    for m in meds:
        if status_df is not None:
            mb = status_df[status_df["medicine_id"] == m.medicine_id]
            unexpired = mb[mb["days_left"] >= 0]
            expired = mb[mb["days_left"] < 0]
            total_qty = int(unexpired["quantity"].sum()) if not unexpired.empty else 0
            expired_qty = int(expired["quantity"].sum()) if not expired.empty else 0
            nearest_expiry = str(unexpired["expiry_date"].iloc[0]) if not unexpired.empty else None
            nearest_days = int(unexpired["days_left"].iloc[0]) if not unexpired.empty else None
            nearest_band = str(unexpired["band"].iloc[0]) if not unexpired.empty else "none"
            batch_count = int(len(unexpired))
        else:
            total_qty = 0
            expired_qty = 0
            nearest_expiry = None
            nearest_days = None
            nearest_band = "none"
            batch_count = 0

        low_stock = total_qty <= max(10, m.lead_time_days * 5)
        if low_stock_only and not low_stock:
            continue

        out.append(
            {
                "medicine_id": m.medicine_id,
                "name": m.name,
                "category": m.category,
                "atc_code": m.atc_code,
                "unit": m.unit,
                "unexpired_stock": total_qty,
                "expired_stock": expired_qty,
                "batch_count": batch_count,
                "nearest_expiry": nearest_expiry,
                "nearest_days_left": nearest_days,
                "nearest_band": nearest_band,
                "stock_value": round(total_qty * m.cost_price, 2),
                "low_stock": low_stock,
            }
        )
    return out


@router.get("/inventory/batches")
def list_batches(
    medicine_id: int | None = None,
    include_zero: bool = False,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    q = db.query(MedicineBatch, Medicine.name).join(
        Medicine, MedicineBatch.medicine_id == Medicine.medicine_id
    )
    if medicine_id is not None:
        q = q.filter(MedicineBatch.medicine_id == medicine_id)
    if not include_zero:
        q = q.filter(MedicineBatch.quantity > 0)
    rows = q.order_by(MedicineBatch.expiry_date, MedicineBatch.batch_id).all()

    today = date.today()
    out = []
    for b, med_name in rows:
        days_left = (b.expiry_date - today).days
        if days_left < 0:
            band = "expired"
        elif days_left <= 30:
            band = "red"
        elif days_left <= 60:
            band = "amber"
        elif days_left <= 90:
            band = "yellow"
        else:
            band = "ok"
        out.append(
            {
                "batch_id": b.batch_id,
                "medicine_id": b.medicine_id,
                "medicine_name": med_name,
                "batch_no": b.batch_no,
                "quantity": b.quantity,
                "cost_price": b.cost_price,
                "expiry_date": b.expiry_date.isoformat(),
                "days_left": days_left,
                "band": band,
                "status": b.status,
            }
        )
    return out


@router.get("/expiry/alerts")
def expiry_alerts(
    include_ok: bool = False,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    """Expiry alerts using ml.expiry_status plus 30/60/90 UI band labels."""
    batches_df = load_batches_df(db)
    if batches_df.empty:
        return []

    med_map = {m.medicine_id: m for m in db.query(Medicine).all()}
    status_df = ml.expiry_status(batches_df)

    # Also include explicitly marked expired batches still holding quantity > 0
    expired_db = (
        db.query(MedicineBatch)
        .filter(MedicineBatch.status == "expired", MedicineBatch.quantity > 0)
        .all()
    )
    seen_ids = set(int(x) for x in status_df["batch_id"].tolist())
    extra_rows = []
    today = date.today()
    for b in expired_db:
        if b.batch_id not in seen_ids:
            extra_rows.append(
                {
                    "batch_id": b.batch_id,
                    "medicine_id": b.medicine_id,
                    "batch_no": b.batch_no,
                    "quantity": b.quantity,
                    "expiry_date": b.expiry_date.isoformat(),
                    "cost_price": b.cost_price,
                    "days_left": (b.expiry_date - today).days,
                    "band": "expired",
                }
            )
    rows = status_df.to_dict("records") + extra_rows

    out = []
    for r in rows:
        days = int(r["days_left"])
        ml_band = str(r["band"])
        if not include_ok and ml_band == "ok":
            continue
        # UI 30/60/90 band distinction (red <= 30, amber 31-60, yellow 61-90)
        if days < 0:
            ui_band = "expired"
        elif days <= 30:
            ui_band = "red"
        elif days <= 60:
            ui_band = "amber"
        elif days <= 90:
            ui_band = "yellow"
        else:
            ui_band = "ok"

        med = med_map.get(int(r["medicine_id"]))
        cost = float(r.get("cost_price") or (med.cost_price if med else 50.0))
        qty = int(r["quantity"])
        out.append(
            {
                "batch_id": int(r["batch_id"]),
                "medicine_id": int(r["medicine_id"]),
                "medicine_name": med.name if med else f"Medicine #{r['medicine_id']}",
                "batch_no": r.get("batch_no"),
                "quantity": qty,
                "expiry_date": str(r["expiry_date"]),
                "days_left": days,
                "band": ml_band,
                "ui_band": ui_band,
                "stock_value": round(qty * cost, 2),
            }
        )
    out.sort(key=lambda x: (x["days_left"], x["batch_id"]))
    return out


@router.get("/stock-rotation")
def stock_rotation_list(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    """FEFO stock rotation list: batches within 90 days of expiry ordered earliest-first."""
    alerts = expiry_alerts(include_ok=False, db=db)
    return [a for a in alerts if a["days_left"] >= 0]


@router.post("/expiry/parse")
def parse_expiry_ocr(
    payload: ExpiryParseRequest,
    _: User = Depends(get_current_user),
):
    parsed = ml.parse_expiry_text(payload.text)
    if parsed is None:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "No expiry date found in text — please enter manually",
        )
    return {"expiry_date": parsed}


@router.post("/expiry/batches/{batch_id}/action")
def record_expiry_action(
    batch_id: int,
    payload: ExpiryActionRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Return to distributor or dispose expired/near-expiry batch. Never reuses expired stock."""
    try:
        batch = db.query(MedicineBatch).filter(MedicineBatch.batch_id == batch_id).first()
        if not batch:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Batch not found")
        if batch.quantity <= 0:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Batch has zero remaining quantity")

        qty = int(payload.quantity if payload.quantity is not None else batch.quantity)
        if qty > batch.quantity:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                f"Cannot {payload.action_type} {qty} units; only {batch.quantity} in batch",
            )

        batch.quantity -= qty
        if batch.quantity == 0:
            batch.status = payload.action_type

        total_val = round(qty * float(batch.cost_price), 2)
        action = ExpiryAction(
            batch_id=batch.batch_id,
            medicine_id=batch.medicine_id,
            action_type=payload.action_type,
            quantity=qty,
            unit_cost=float(batch.cost_price),
            total_value=total_val,
            action_date=date.today(),
            notes=payload.notes,
            performed_by=current_user.user_id,
        )
        db.add(action)
        db.commit()
        return {
            "action_id": action.action_id,
            "batch_id": batch.batch_id,
            "action_type": payload.action_type,
            "quantity": qty,
            "total_value": total_val,
            "remaining_quantity": batch.quantity,
        }
    except HTTPException:
        db.rollback()
        raise
    except Exception as exc:
        db.rollback()
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, f"Expiry action failed: {exc}")


@router.post("/inventory/import-csv")
async def import_batches_csv(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Import stock batches from CSV (columns: medicine_id, batch_no, quantity, expiry_date[, unit_cost])."""
    content = (await file.read()).decode("utf-8-sig")
    reader = csv.DictReader(io.StringIO(content))
    required = {"medicine_id", "batch_no", "quantity", "expiry_date"}
    if not reader.fieldnames or not required.issubset(set(reader.fieldnames)):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            f"CSV must include columns: {sorted(required)}",
        )

    meds = {m.medicine_id: m for m in db.query(Medicine).all()}
    imported = 0
    try:
        for row in reader:
            mid = int(row["medicine_id"])
            med = meds.get(mid)
            if not med:
                raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Unknown medicine_id {mid}")
            qty = int(row["quantity"])
            if qty <= 0:
                raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Quantity must be > 0 for batch {row['batch_no']}")
            exp_dt = date.fromisoformat(row["expiry_date"].strip())
            unit_cost = float(row.get("unit_cost") or med.cost_price)
            batch = MedicineBatch(
                medicine_id=mid,
                supplier_id=med.supplier_id,
                batch_no=row["batch_no"].strip(),
                quantity=qty,
                cost_price=unit_cost,
                expiry_date=exp_dt,
                received_date=date.today(),
                status="expired" if exp_dt < date.today() else "active",
            )
            db.add(batch)
            db.flush()
            db.add(
                Purchase(
                    supplier_id=med.supplier_id,
                    medicine_id=mid,
                    batch_id=batch.batch_id,
                    batch_no=batch.batch_no,
                    quantity=qty,
                    unit_cost=unit_cost,
                    expiry_date=exp_dt,
                    purchase_date=date.today(),
                    notes=f"CSV import ({file.filename})",
                    created_by=current_user.user_id,
                )
            )
            imported += 1
        db.commit()
        return {"imported_batches": imported}
    except HTTPException:
        db.rollback()
        raise
    except Exception as exc:
        db.rollback()
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"CSV import failed: {exc}")
