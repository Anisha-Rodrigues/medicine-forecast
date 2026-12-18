from __future__ import annotations

import csv
import io
from datetime import date, datetime
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy.orm import Session

from ..auth_utils import get_current_user
from ..database import get_db
from ..ml_bridge import load_batches_df, ml, refresh_medicine_stock_recommendation
from ..models import ExpiryAction, Medicine, MedicineBatch, Purchase, ReorderRecommendation, ReturnRequest, Supplier, User
from ..schemas import ExpiryActionRequest, ExpiryParseRequest, ReturnRequestUpdate

router = APIRouter(tags=["inventory & expiry"])


def check_return_eligibility(
    days_left: int,
    med: Medicine | None,
    supplier: Supplier | None,
) -> tuple[bool, bool, str | None]:
    """Validate whether a batch can be returned to its supplier.

    Returns (return_eligible, supplier_missing, ineligible_reason).
    """
    if supplier is None:
        return (
            False,
            True,
            "No supplier linked to this batch or medicine; assign a verified supplier or dispose.",
        )
    if med and (not getattr(med, "return_eligible", True) or int(med.cold_chain or 0) == 1):
        return (
            False,
            False,
            "Cold-chain or non-returnable medicine cannot be returned to distributor.",
        )
    if days_left < 0:
        if not getattr(supplier, "accepts_expired_returns", True):
            return (
                False,
                False,
                f"{supplier.name} does not accept already-expired returns.",
            )
        window = int(getattr(supplier, "return_window_days", 30) or 0)
        days_expired = abs(days_left)
        if days_expired > window:
            return (
                False,
                False,
                f"Expired {days_expired}d ago (exceeds {supplier.name}'s {window}d return window).",
            )
    return (True, False, None)


@router.get("/inventory")
def inventory_summary(
    low_stock_only: bool = Query(False),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    """Per-medicine inventory summary with unexpired stock, reorder point, supplier, and low-stock flag."""
    meds = db.query(Medicine).order_by(Medicine.medicine_id).all()
    sups = {s.supplier_id: s for s in db.query(Supplier).all()}
    rec_map = {}
    for rec in db.query(ReorderRecommendation).order_by(ReorderRecommendation.recommendation_id.desc()).all():
        rec_map.setdefault(rec.medicine_id, rec)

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

        rec = rec_map.get(m.medicine_id)
        reorder_pt = float(rec.reorder_point) if rec else float(max(10, m.lead_time_days * 5))
        low_stock = float(total_qty) <= reorder_pt
        if low_stock_only and not low_stock:
            continue

        sup = sups.get(m.supplier_id) if m.supplier_id else None
        out.append(
            {
                "medicine_id": m.medicine_id,
                "name": m.name,
                "category": m.category,
                "atc_code": m.atc_code,
                "unit": m.unit,
                "supplier_id": m.supplier_id,
                "supplier_name": sup.name if sup else None,
                "unexpired_stock": total_qty,
                "expired_stock": expired_qty,
                "batch_count": batch_count,
                "nearest_expiry": nearest_expiry,
                "nearest_days_left": nearest_days,
                "nearest_band": nearest_band,
                "stock_value": round(total_qty * m.cost_price, 2),
                "reorder_point": round(reorder_pt, 1),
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
    q = db.query(MedicineBatch, Medicine).join(
        Medicine, MedicineBatch.medicine_id == Medicine.medicine_id
    )
    if medicine_id is not None:
        q = q.filter(MedicineBatch.medicine_id == medicine_id)
    if not include_zero:
        q = q.filter(MedicineBatch.quantity > 0)
    rows = q.order_by(MedicineBatch.expiry_date, MedicineBatch.batch_id).all()
    sups = {s.supplier_id: s for s in db.query(Supplier).all()}

    today = date.today()
    out = []
    for b, med in rows:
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
        sup_id = b.supplier_id or med.supplier_id
        sup = sups.get(sup_id) if sup_id else None
        out.append(
            {
                "batch_id": b.batch_id,
                "medicine_id": b.medicine_id,
                "medicine_name": med.name,
                "supplier_id": sup.supplier_id if sup else None,
                "supplier_name": sup.name if sup else None,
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
    """Expiry alerts using ml.expiry_status plus 30/60/90 UI bands, supplier info, and return eligibility."""
    batches_df = load_batches_df(db)
    med_map = {m.medicine_id: m for m in db.query(Medicine).all()}
    sup_map = {s.supplier_id: s for s in db.query(Supplier).all()}
    all_db_batches = {
        b.batch_id: b
        for b in db.query(MedicineBatch).filter(MedicineBatch.quantity > 0).all()
    }

    rows = []
    seen_ids: set[int] = set()
    if not batches_df.empty:
        status_df = ml.expiry_status(batches_df)
        seen_ids = set(int(x) for x in status_df["batch_id"].tolist())
        rows.extend(status_df.to_dict("records"))

    # Also include explicitly marked expired batches still holding quantity > 0
    today = date.today()
    for b in all_db_batches.values():
        if b.status == "expired" and b.batch_id not in seen_ids:
            rows.append(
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

    if not rows:
        return []

    out = []
    for r in rows:
        days = int(r["days_left"])
        ml_band = str(r["band"])
        if not include_ok and ml_band == "ok":
            continue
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

        bid = int(r["batch_id"])
        mid = int(r["medicine_id"])
        med = med_map.get(mid)
        batch_obj = all_db_batches.get(bid)
        sup_id = (batch_obj.supplier_id if batch_obj else None) or (med.supplier_id if med else None)
        sup = sup_map.get(sup_id) if sup_id else None
        eligible, supplier_missing, inelig_reason = check_return_eligibility(days, med, sup)

        cost = float(r.get("cost_price") or (med.cost_price if med else 50.0))
        qty = int(r["quantity"])
        out.append(
            {
                "batch_id": bid,
                "medicine_id": mid,
                "medicine_name": med.name if med else f"Medicine #{mid}",
                "batch_no": r.get("batch_no"),
                "quantity": qty,
                "expiry_date": str(r["expiry_date"]),
                "days_left": days,
                "band": ml_band,
                "ui_band": ui_band,
                "stock_value": round(qty * cost, 2),
                "supplier_id": sup.supplier_id if sup else None,
                "supplier_name": sup.name if sup else None,
                "supplier_contact": sup.contact_person if sup else None,
                "supplier_phone": sup.phone if sup else None,
                "supplier_email": sup.email if sup else None,
                "supplier_address": sup.address if sup else None,
                "accepts_expired_returns": bool(sup.accepts_expired_returns) if sup else False,
                "return_window_days": int(sup.return_window_days) if sup else 0,
                "supplier_missing": supplier_missing,
                "return_eligible": eligible,
                "return_ineligible_reason": inelig_reason,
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
    """Return to distributor (with eligibility check + ReturnRequest) or dispose expired/near-expiry batch."""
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

        med = db.query(Medicine).filter(Medicine.medicine_id == batch.medicine_id).first()
        sup_id = batch.supplier_id or (med.supplier_id if med else None)
        sup = db.query(Supplier).filter(Supplier.supplier_id == sup_id).first() if sup_id else None
        days_left = (batch.expiry_date - date.today()).days

        if payload.action_type == "returned":
            eligible, _, reason = check_return_eligibility(days_left, med, sup)
            if not eligible:
                raise HTTPException(status.HTTP_400_BAD_REQUEST, reason or "Batch is not eligible for supplier return")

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

        return_id = None
        if payload.action_type == "returned":
            ret_req = ReturnRequest(
                batch_id=batch.batch_id,
                medicine_id=batch.medicine_id,
                supplier_id=sup.supplier_id if sup else None,
                quantity=qty,
                unit_cost=float(batch.cost_price),
                total_value=total_val,
                status="requested",
                notes=payload.notes,
                requested_by=current_user.user_id,
            )
            db.add(ret_req)
            db.flush()
            return_id = ret_req.return_id

        db.commit()
        refresh_medicine_stock_recommendation(db, batch.medicine_id)
        return {
            "action_id": action.action_id,
            "return_id": return_id,
            "batch_id": batch.batch_id,
            "action_type": payload.action_type,
            "quantity": qty,
            "total_value": total_val,
            "remaining_quantity": batch.quantity,
            "supplier_name": sup.name if sup else None,
        }
    except HTTPException:
        db.rollback()
        raise
    except Exception as exc:
        db.rollback()
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, f"Expiry action failed: {exc}")


@router.get("/expiry/returns")
def list_return_requests(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    """List tracked supplier return requests with medicine, batch, and supplier details."""
    meds = {m.medicine_id: m for m in db.query(Medicine).all()}
    sups = {s.supplier_id: s for s in db.query(Supplier).all()}
    batches = {b.batch_id: b for b in db.query(MedicineBatch).all()}
    rows = db.query(ReturnRequest).order_by(ReturnRequest.return_id.desc()).all()
    out = []
    for r in rows:
        med = meds.get(r.medicine_id)
        sup = sups.get(r.supplier_id) if r.supplier_id else None
        b = batches.get(r.batch_id)
        out.append(
            {
                "return_id": r.return_id,
                "batch_id": r.batch_id,
                "batch_no": b.batch_no if b else f"#{r.batch_id}",
                "expiry_date": b.expiry_date.isoformat() if b else None,
                "medicine_id": r.medicine_id,
                "medicine_name": med.name if med else f"Medicine #{r.medicine_id}",
                "supplier_id": r.supplier_id,
                "supplier_name": sup.name if sup else "Unassigned Supplier",
                "supplier_phone": sup.phone if sup else None,
                "supplier_address": sup.address if sup else None,
                "quantity": r.quantity,
                "unit_cost": r.unit_cost,
                "total_value": r.total_value,
                "status": r.status,
                "notes": r.notes,
                "created_at": r.created_at.isoformat(),
                "updated_at": r.updated_at.isoformat(),
            }
        )
    return out


@router.patch("/expiry/returns/{return_id}")
def update_return_request(
    return_id: int,
    payload: ReturnRequestUpdate,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    req = db.query(ReturnRequest).filter(ReturnRequest.return_id == return_id).first()
    if not req:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Return request not found")
    req.status = payload.status
    if payload.notes is not None:
        req.notes = payload.notes
    req.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(req)
    return {"return_id": req.return_id, "status": req.status, "updated_at": req.updated_at.isoformat()}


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
    imported_mids: set[int] = set()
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
            imported_mids.add(mid)
        db.commit()
        for mid_done in imported_mids:
            refresh_medicine_stock_recommendation(db, mid_done)
        return {"imported_batches": imported}
    except HTTPException:
        db.rollback()
        raise
    except Exception as exc:
        db.rollback()
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"CSV import failed: {exc}")
