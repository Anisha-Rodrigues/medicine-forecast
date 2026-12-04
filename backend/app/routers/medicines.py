from __future__ import annotations

from datetime import date
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..auth_utils import get_current_user, require_owner
from ..database import get_db
from ..models import Medicine, MedicineBatch, Supplier, User
from ..schemas import (
    MedicineCreate,
    MedicineOut,
    MedicineUpdate,
    SupplierCreate,
    SupplierOut,
    SupplierUpdate,
)

router = APIRouter(tags=["medicines & suppliers"])


@router.get("/medicines", response_model=list[MedicineOut])
def list_medicines(
    q: str | None = Query(None, description="Search by name, category or ATC code"),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    query = db.query(Medicine)
    if q:
        like = f"%{q.strip()}%"
        query = query.filter(
            (Medicine.name.ilike(like))
            | (Medicine.category.ilike(like))
            | (Medicine.atc_code.ilike(like))
        )
    meds = query.order_by(Medicine.medicine_id).all()

    today = date.today()
    stock_rows = (
        db.query(
            MedicineBatch.medicine_id,
            func.coalesce(func.sum(MedicineBatch.quantity), 0).label("qty"),
        )
        .filter(
            MedicineBatch.status == "active",
            MedicineBatch.expiry_date >= today,
            MedicineBatch.quantity > 0,
        )
        .group_by(MedicineBatch.medicine_id)
        .all()
    )
    stock_map = {int(r.medicine_id): int(r.qty) for r in stock_rows}
    out = []
    for m in meds:
        item = MedicineOut.model_validate(m)
        item.total_unexpired_stock = stock_map.get(m.medicine_id, 0)
        out.append(item)
    return out


@router.get("/medicines/{medicine_id}", response_model=MedicineOut)
def get_medicine(
    medicine_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    med = db.query(Medicine).filter(Medicine.medicine_id == medicine_id).first()
    if not med:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Medicine not found")
    qty = (
        db.query(func.coalesce(func.sum(MedicineBatch.quantity), 0))
        .filter(
            MedicineBatch.medicine_id == medicine_id,
            MedicineBatch.status == "active",
            MedicineBatch.expiry_date >= date.today(),
        )
        .scalar()
    )
    item = MedicineOut.model_validate(med)
    item.total_unexpired_stock = int(qty or 0)
    return item


@router.post("/medicines", response_model=MedicineOut, status_code=status.HTTP_201_CREATED)
def create_medicine(
    payload: MedicineCreate,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    if db.query(Medicine).filter(Medicine.name == payload.name).first():
        raise HTTPException(status.HTTP_409_CONFLICT, "Medicine name already exists")
    med = Medicine(**payload.model_dump())
    db.add(med)
    db.commit()
    db.refresh(med)
    item = MedicineOut.model_validate(med)
    item.total_unexpired_stock = 0
    return item


@router.put("/medicines/{medicine_id}", response_model=MedicineOut)
def update_medicine(
    medicine_id: int,
    payload: MedicineUpdate,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    med = db.query(Medicine).filter(Medicine.medicine_id == medicine_id).first()
    if not med:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Medicine not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(med, k, v)
    db.commit()
    db.refresh(med)
    return get_medicine(medicine_id, db)


@router.delete("/medicines/{medicine_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_medicine(
    medicine_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_owner),
):
    med = db.query(Medicine).filter(Medicine.medicine_id == medicine_id).first()
    if not med:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Medicine not found")
    db.delete(med)
    db.commit()


# ---- Suppliers ----
@router.get("/suppliers", response_model=list[SupplierOut])
def list_suppliers(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    return db.query(Supplier).order_by(Supplier.supplier_id).all()


@router.post("/suppliers", response_model=SupplierOut, status_code=status.HTTP_201_CREATED)
def create_supplier(
    payload: SupplierCreate,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    if db.query(Supplier).filter(Supplier.name == payload.name).first():
        raise HTTPException(status.HTTP_409_CONFLICT, "Supplier already exists")
    sup = Supplier(**payload.model_dump())
    db.add(sup)
    db.commit()
    db.refresh(sup)
    return sup


@router.put("/suppliers/{supplier_id}", response_model=SupplierOut)
def update_supplier(
    supplier_id: int,
    payload: SupplierUpdate,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    sup = db.query(Supplier).filter(Supplier.supplier_id == supplier_id).first()
    if not sup:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Supplier not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(sup, k, v)
    db.commit()
    db.refresh(sup)
    return sup
