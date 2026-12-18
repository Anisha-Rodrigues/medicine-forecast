from __future__ import annotations

from datetime import date, datetime
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from .database import Base


class User(Base):
    __tablename__ = "users"

    user_id = Column(Integer, primary_key=True, index=True)
    username = Column(String(64), unique=True, nullable=False, index=True)
    full_name = Column(String(120), nullable=False)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(20), nullable=False, default="staff")  # owner | staff
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)


class Supplier(Base):
    __tablename__ = "suppliers"

    supplier_id = Column(Integer, primary_key=True, index=True)
    name = Column(String(150), unique=True, nullable=False)
    contact_person = Column(String(120), nullable=True)
    phone = Column(String(40), nullable=True)
    email = Column(String(120), nullable=True)
    address = Column(Text, nullable=True)
    lead_time_days = Column(Integer, nullable=False, default=3)
    accepts_expired_returns = Column(Boolean, nullable=False, default=True)
    return_window_days = Column(Integer, nullable=False, default=30)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    medicines = relationship("Medicine", back_populates="supplier")


class Medicine(Base):
    __tablename__ = "medicines"

    medicine_id = Column(Integer, primary_key=True, index=True)
    name = Column(String(180), unique=True, nullable=False, index=True)
    category = Column(String(80), nullable=False, default="general")
    atc_code = Column(String(20), nullable=True, index=True)
    unit = Column(String(32), nullable=False, default="pack")
    lead_time_days = Column(Integer, nullable=False, default=3)
    shelf_life_days = Column(Integer, nullable=False, default=730)
    cold_chain = Column(Integer, nullable=False, default=0)  # 0 or 1 per ML contract
    return_eligible = Column(Boolean, nullable=False, default=True)
    cost_price = Column(Float, nullable=False, default=50.0)
    selling_price = Column(Float, nullable=False, default=75.0)
    supplier_id = Column(Integer, ForeignKey("suppliers.supplier_id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    supplier = relationship("Supplier", back_populates="medicines")
    batches = relationship("MedicineBatch", back_populates="medicine", cascade="all, delete-orphan")


class MedicineBatch(Base):
    __tablename__ = "medicine_batches"
    __table_args__ = (
        CheckConstraint("quantity >= 0", name="ck_batch_qty_nonneg"),
        Index("ix_batches_med_expiry", "medicine_id", "expiry_date"),
    )

    batch_id = Column(Integer, primary_key=True, index=True)
    medicine_id = Column(Integer, ForeignKey("medicines.medicine_id", ondelete="CASCADE"), nullable=False, index=True)
    supplier_id = Column(Integer, ForeignKey("suppliers.supplier_id", ondelete="SET NULL"), nullable=True)
    batch_no = Column(String(64), nullable=False, index=True)
    quantity = Column(Integer, nullable=False, default=0)
    cost_price = Column(Float, nullable=False, default=50.0)
    expiry_date = Column(Date, nullable=False, index=True)
    received_date = Column(Date, nullable=False, default=date.today)
    status = Column(String(20), nullable=False, default="active")  # active | expired | returned | disposed
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    medicine = relationship("Medicine", back_populates="batches")


class Purchase(Base):
    __tablename__ = "purchases"

    purchase_id = Column(Integer, primary_key=True, index=True)
    supplier_id = Column(Integer, ForeignKey("suppliers.supplier_id", ondelete="SET NULL"), nullable=True)
    medicine_id = Column(Integer, ForeignKey("medicines.medicine_id", ondelete="CASCADE"), nullable=False, index=True)
    batch_id = Column(Integer, ForeignKey("medicine_batches.batch_id", ondelete="SET NULL"), nullable=True)
    batch_no = Column(String(64), nullable=False)
    quantity = Column(Integer, nullable=False)
    unit_cost = Column(Float, nullable=False)
    expiry_date = Column(Date, nullable=False)
    purchase_date = Column(Date, nullable=False, default=date.today, index=True)
    notes = Column(Text, nullable=True)
    created_by = Column(Integer, ForeignKey("users.user_id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)


class Sale(Base):
    __tablename__ = "sales"
    __table_args__ = (
        CheckConstraint("units_sold >= 0", name="ck_sales_units_nonneg"),
        Index("ix_sales_date_med", "date", "medicine_id"),
    )

    sale_id = Column(Integer, primary_key=True, index=True)
    date = Column(Date, nullable=False, index=True)
    medicine_id = Column(Integer, ForeignKey("medicines.medicine_id", ondelete="CASCADE"), nullable=False, index=True)
    units_sold = Column(Float, nullable=False)
    stockout = Column(Integer, nullable=False, default=0)
    unit_price = Column(Float, nullable=False, default=0.0)
    total_amount = Column(Float, nullable=False, default=0.0)
    recorded_by = Column(Integer, ForeignKey("users.user_id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    allocations = relationship("SaleAllocation", back_populates="sale", cascade="all, delete-orphan")


class SaleAllocation(Base):
    __tablename__ = "sale_allocations"

    allocation_id = Column(Integer, primary_key=True, index=True)
    sale_id = Column(Integer, ForeignKey("sales.sale_id", ondelete="CASCADE"), nullable=False, index=True)
    batch_id = Column(Integer, ForeignKey("medicine_batches.batch_id", ondelete="CASCADE"), nullable=False, index=True)
    quantity_taken = Column(Integer, nullable=False)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)

    sale = relationship("Sale", back_populates="allocations")


class ExpiryAction(Base):
    __tablename__ = "expiry_actions"

    action_id = Column(Integer, primary_key=True, index=True)
    batch_id = Column(Integer, ForeignKey("medicine_batches.batch_id", ondelete="CASCADE"), nullable=False, index=True)
    medicine_id = Column(Integer, ForeignKey("medicines.medicine_id", ondelete="CASCADE"), nullable=False, index=True)
    action_type = Column(String(20), nullable=False)  # returned | disposed
    quantity = Column(Integer, nullable=False)
    unit_cost = Column(Float, nullable=False)
    total_value = Column(Float, nullable=False)
    action_date = Column(Date, nullable=False, default=date.today, index=True)
    notes = Column(Text, nullable=True)
    performed_by = Column(Integer, ForeignKey("users.user_id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)


class DemandForecast(Base):
    __tablename__ = "demand_forecasts"
    __table_args__ = (
        UniqueConstraint("medicine_id", "forecast_date", name="uq_forecast_med_date"),
        Index("ix_forecasts_med_date", "medicine_id", "forecast_date"),
    )

    forecast_id = Column(Integer, primary_key=True, index=True)
    medicine_id = Column(Integer, ForeignKey("medicines.medicine_id", ondelete="CASCADE"), nullable=False, index=True)
    forecast_date = Column(Date, nullable=False, index=True)
    predicted_units = Column(Float, nullable=False)
    lower = Column(Float, nullable=False)
    upper = Column(Float, nullable=False)
    actual_units = Column(Float, nullable=True)
    model_name = Column(String(64), nullable=False)
    model_version = Column(String(64), nullable=False)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)


class ReorderRecommendation(Base):
    __tablename__ = "reorder_recommendations"

    recommendation_id = Column(Integer, primary_key=True, index=True)
    medicine_id = Column(Integer, ForeignKey("medicines.medicine_id", ondelete="CASCADE"), nullable=False, index=True)
    avg_daily_demand = Column(Float, nullable=False)
    reorder_point = Column(Float, nullable=False)
    safety_stock = Column(Float, nullable=False)
    stock_position = Column(Float, nullable=False)
    reorder_needed = Column(Boolean, nullable=False)
    suggested_order_qty = Column(Integer, nullable=False)
    capped_by_shelf_life = Column(Boolean, nullable=False, default=False)
    days_of_cover = Column(Float, nullable=True)
    model_name = Column(String(64), nullable=False)
    model_version = Column(String(64), nullable=False)
    status = Column(String(20), nullable=False, default="pending")  # pending | accepted | dismissed
    decided_by = Column(Integer, ForeignKey("users.user_id", ondelete="SET NULL"), nullable=True)
    decided_at = Column(DateTime, nullable=True)
    sent_to_staff = Column(Boolean, nullable=False, default=False)
    sent_by = Column(Integer, ForeignKey("users.user_id", ondelete="SET NULL"), nullable=True)
    sent_at = Column(DateTime, nullable=True)
    staff_acknowledged = Column(Boolean, nullable=False, default=False)
    acknowledged_by = Column(Integer, ForeignKey("users.user_id", ondelete="SET NULL"), nullable=True)
    acknowledged_at = Column(DateTime, nullable=True)
    staff_note = Column(Text, nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)


class ReturnRequest(Base):
    __tablename__ = "return_requests"

    return_id = Column(Integer, primary_key=True, index=True)
    batch_id = Column(Integer, ForeignKey("medicine_batches.batch_id", ondelete="CASCADE"), nullable=False, index=True)
    medicine_id = Column(Integer, ForeignKey("medicines.medicine_id", ondelete="CASCADE"), nullable=False, index=True)
    supplier_id = Column(Integer, ForeignKey("suppliers.supplier_id", ondelete="SET NULL"), nullable=True, index=True)
    quantity = Column(Integer, nullable=False)
    unit_cost = Column(Float, nullable=False)
    total_value = Column(Float, nullable=False)
    status = Column(String(20), nullable=False, default="requested")  # requested | approved | completed | rejected
    notes = Column(Text, nullable=True)
    requested_by = Column(Integer, ForeignKey("users.user_id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow)


class ModelMetric(Base):
    __tablename__ = "model_metrics"

    metric_id = Column(Integer, primary_key=True, index=True)
    scope = Column(String(40), nullable=False)
    split = Column(String(30), nullable=False)
    model = Column(String(40), nullable=False)
    n_series = Column(Integer, nullable=False)
    mae = Column(Float, nullable=False)
    rmse = Column(Float, nullable=False)
    wape = Column(Float, nullable=False)
    bias = Column(Float, nullable=False)
    wape_7d = Column(Float, nullable=False)
    model_version = Column(String(64), nullable=False)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
