from __future__ import annotations

from datetime import date, datetime
from typing import Literal, Optional
from pydantic import BaseModel, Field


# ---- Auth ----
class LoginRequest(BaseModel):
    username: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: "UserOut"


class UserCreate(BaseModel):
    username: str = Field(..., min_length=2, max_length=64)
    full_name: str = Field(..., min_length=2, max_length=120)
    password: str = Field(..., min_length=4, max_length=128)
    role: Literal["owner", "staff"] = "staff"


class UserOut(BaseModel):
    user_id: int
    username: str
    full_name: str
    role: str
    is_active: bool

    model_config = {"from_attributes": True}


class UserUpdate(BaseModel):
    full_name: Optional[str] = Field(None, min_length=2, max_length=120)
    role: Optional[Literal["owner", "staff"]] = None
    is_active: Optional[bool] = None
    password: Optional[str] = Field(None, min_length=4, max_length=128)


# ---- Suppliers ----
class SupplierBase(BaseModel):
    name: str = Field(..., min_length=2, max_length=150)
    contact_person: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    address: Optional[str] = None
    lead_time_days: int = Field(3, ge=1, le=90)
    accepts_expired_returns: bool = True
    return_window_days: int = Field(30, ge=0, le=365)


class SupplierCreate(SupplierBase):
    pass


class SupplierUpdate(BaseModel):
    name: Optional[str] = None
    contact_person: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    address: Optional[str] = None
    lead_time_days: Optional[int] = Field(None, ge=1, le=90)
    accepts_expired_returns: Optional[bool] = None
    return_window_days: Optional[int] = Field(None, ge=0, le=365)


class SupplierOut(SupplierBase):
    supplier_id: int

    model_config = {"from_attributes": True}


# ---- Medicines ----
class MedicineBase(BaseModel):
    name: str = Field(..., min_length=2, max_length=180)
    category: str = "general"
    atc_code: Optional[str] = None
    unit: str = "pack"
    lead_time_days: int = Field(3, ge=1, le=90)
    shelf_life_days: int = Field(730, ge=30, le=3650)
    cold_chain: int = Field(0, ge=0, le=1)
    return_eligible: bool = True
    cost_price: float = Field(50.0, ge=0)
    selling_price: float = Field(75.0, ge=0)
    supplier_id: Optional[int] = None


class MedicineCreate(MedicineBase):
    pass


class MedicineUpdate(BaseModel):
    name: Optional[str] = None
    category: Optional[str] = None
    atc_code: Optional[str] = None
    unit: Optional[str] = None
    lead_time_days: Optional[int] = Field(None, ge=1, le=90)
    shelf_life_days: Optional[int] = Field(None, ge=30, le=3650)
    cold_chain: Optional[int] = Field(None, ge=0, le=1)
    return_eligible: Optional[bool] = None
    cost_price: Optional[float] = Field(None, ge=0)
    selling_price: Optional[float] = Field(None, ge=0)
    supplier_id: Optional[int] = None


class MedicineOut(MedicineBase):
    medicine_id: int
    total_unexpired_stock: Optional[int] = None

    model_config = {"from_attributes": True}


# ---- Purchases (Stock-in) ----
class PurchaseCreate(BaseModel):
    medicine_id: int
    supplier_id: Optional[int] = None
    batch_no: str = Field(..., min_length=1, max_length=64)
    quantity: int = Field(..., gt=0)
    unit_cost: Optional[float] = Field(None, ge=0)
    expiry_date: date
    purchase_date: Optional[date] = None
    notes: Optional[str] = None


class PurchaseOut(BaseModel):
    purchase_id: int
    supplier_id: Optional[int]
    medicine_id: int
    medicine_name: Optional[str] = None
    batch_id: Optional[int]
    batch_no: str
    quantity: int
    unit_cost: float
    expiry_date: date
    purchase_date: date
    notes: Optional[str]

    model_config = {"from_attributes": True}


# ---- Sales (FEFO) ----
class SaleCreate(BaseModel):
    medicine_id: int
    quantity: int = Field(..., gt=0)
    sale_date: Optional[date] = None
    unit_price: Optional[float] = Field(None, ge=0)


class AllocationOut(BaseModel):
    batch_id: int
    batch_no: str
    expiry_date: date
    take: int


class SaleOut(BaseModel):
    sale_id: int
    medicine_id: int
    medicine_name: str
    date: date
    units_sold: float
    unit_price: float
    total_amount: float
    allocations: list[AllocationOut]
    message: str


# ---- Expiry & Inventory ----
class ExpiryParseRequest(BaseModel):
    text: str


class ExpiryActionRequest(BaseModel):
    action_type: Literal["returned", "disposed"]
    quantity: Optional[int] = Field(None, gt=0)
    notes: Optional[str] = None


class ReturnRequestUpdate(BaseModel):
    status: Literal["requested", "approved", "completed", "rejected"]
    notes: Optional[str] = None


# ---- Forecasts & Recommendations ----
class ForecastRunRequest(BaseModel):
    horizon_days: int = Field(30, ge=7, le=90)
    as_of: Optional[str] = None
    refresh_recommendations: bool = True


class ReorderDecisionOut(BaseModel):
    recommendation_id: int
    medicine_id: int
    status: str
    decided_at: Optional[datetime]
    sent_to_staff: bool = False
    sent_at: Optional[datetime] = None
    staff_acknowledged: bool = False
    acknowledged_at: Optional[datetime] = None


class ReorderReceiveRequest(BaseModel):
    staff_note: Optional[str] = None
