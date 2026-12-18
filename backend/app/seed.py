from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path
import numpy as np
import pandas as pd
from sqlalchemy.orm import Session

from .auth_utils import hash_password
from .config import settings
from .ml_bridge import (
    generate_and_store_recommendations,
    run_and_store_forecasts,
    sync_model_metrics_from_csv,
)
from .models import (
    DemandForecast,
    ExpiryAction,
    Medicine,
    MedicineBatch,
    Purchase,
    Sale,
    Supplier,
    User,
)

# 12 extra realistic pharmacy medicines alongside the 8 ATC drug groups = 20 medicines total
EXTRA_MEDICINES = [
    ("Amoxicillin 500mg Caps", "antibiotic", "J01CA04", "strip", 3, 730, 0, 62.0, 95.0),
    ("Azithromycin 500mg Tabs", "antibiotic", "J01FA10", "strip", 3, 730, 0, 78.0, 118.0),
    ("Metformin 500mg SR", "diabetes", "A10BA02", "strip", 4, 730, 0, 28.0, 46.0),
    ("Glimepiride 2mg Tabs", "diabetes", "A10BB12", "strip", 4, 730, 0, 42.0, 68.0),
    ("Amlodipine 5mg Tabs", "cardiovascular", "C08CA01", "strip", 3, 730, 0, 24.0, 42.0),
    ("Atorvastatin 10mg Tabs", "cardiovascular", "C10AA05", "strip", 3, 730, 0, 48.0, 78.0),
    ("Pantoprazole 40mg Tabs", "gastrointestinal", "A02BC02", "strip", 3, 730, 0, 52.0, 88.0),
    ("Omeprazole 20mg Caps", "gastrointestinal", "A02BC01", "strip", 3, 730, 0, 35.0, 60.0),
    ("Cetirizine 10mg Tabs", "respiratory", "R06AE07", "strip", 2, 730, 0, 18.0, 34.0),
    ("Montelukast 10mg Tabs", "respiratory", "R03DC03", "strip", 3, 540, 0, 85.0, 132.0),
    ("Insulin Glargine Pen", "diabetes", "A10AE04", "pen", 5, 365, 1, 420.0, 560.0),
    ("ORS Rehydration Sachet", "electrolyte", "A07CA", "box", 2, 730, 0, 110.0, 155.0),
]

ATC_PRICES = {
    "M01AB": (65.0, 98.0),
    "M01AE": (58.0, 89.0),
    "N02BA": (32.0, 52.0),
    "N02BE": (25.0, 42.0),
    "N05B": (95.0, 145.0),
    "N05C": (110.0, 165.0),
    "R03": (140.0, 210.0),
    "R06": (40.0, 66.0),
}


def seed_database(db: Session, force: bool = False) -> dict:
    """Seed users, 3 suppliers, 20 medicines, sales history, batches, forecasts & recommendations."""
    if not force and db.query(Medicine).count() > 0:
        sync_model_metrics_from_csv(db)
        return {"seeded": False, "reason": "Database already populated"}

    # 1. Users
    if db.query(User).count() == 0:
        db.add_all(
            [
                User(
                    username="owner",
                    full_name="Dr. Ananya Sharma",
                    password_hash=hash_password("owner123"),
                    role="owner",
                    is_active=True,
                ),
                User(
                    username="staff",
                    full_name="Ravi Kumar",
                    password_hash=hash_password("staff123"),
                    role="staff",
                    is_active=True,
                ),
            ]
        )
        db.flush()

    # 2. 3 Suppliers
    suppliers = db.query(Supplier).all()
    if not suppliers:
        suppliers = [
            Supplier(
                name="MedLife Distributors",
                contact_person="Suresh Nair",
                phone="+91-98450-11223",
                email="orders@medlifedist.in",
                address="42 Pharma Hub, Bengaluru",
                lead_time_days=3,
            ),
            Supplier(
                name="Apollo Wholesale Pharma",
                contact_person="Meera Iyer",
                phone="+91-98450-33445",
                email="supply@apollowholesale.in",
                address="18 Industrial Estate, Chennai",
                lead_time_days=4,
            ),
            Supplier(
                name="Apex Health Supply",
                contact_person="Vikram Joshi",
                phone="+91-98450-55667",
                email="dispatch@apexhealth.in",
                address="7B Cold Chain Park, Hyderabad",
                lead_time_days=5,
            ),
        ]
        db.add_all(suppliers)
        db.flush()

    art_dir = Path(settings.ML_ARTIFACTS_DIR)
    sample_meds_df = pd.read_csv(art_dir / "sample_medicines.csv")
    sample_sales_df = pd.read_csv(art_dir / "sample_sales.csv")
    sample_batches_df = pd.read_csv(art_dir / "sample_batches.csv")

    # 3. 20 Medicines (8 ATC groups from ML dataset + 12 common pharmacy SKUs)
    med_id_map: dict[int, Medicine] = {}
    for idx, row in enumerate(sample_meds_df.itertuples(index=False)):
        cost, sell = ATC_PRICES.get(str(row.atc_code), (50.0, 80.0))
        sup = suppliers[idx % len(suppliers)]
        med = Medicine(
            medicine_id=int(row.medicine_id),
            name=str(row.name),
            category=str(row.category),
            atc_code=str(row.atc_code),
            unit="pack",
            lead_time_days=int(row.lead_time_days),
            shelf_life_days=int(row.shelf_life_days),
            cold_chain=int(row.cold_chain),
            cost_price=cost,
            selling_price=sell,
            supplier_id=sup.supplier_id,
        )
        db.add(med)
        db.flush()
        med_id_map[int(row.medicine_id)] = med

    for idx, (name, cat, atc, unit, lt, sl, cc, cost, sell) in enumerate(EXTRA_MEDICINES, start=9):
        sup = suppliers[idx % len(suppliers)]
        med = Medicine(
            medicine_id=idx,
            name=name,
            category=cat,
            atc_code=atc,
            unit=unit,
            lead_time_days=lt,
            shelf_life_days=sl,
            cold_chain=cc,
            cost_price=cost,
            selling_price=sell,
            supplier_id=sup.supplier_id,
        )
        db.add(med)
        db.flush()
        med_id_map[idx] = med

    # 4. Shift sample dates by an exact multiple of 7 days so weekday patterns match
    #    while the latest sale date lands on yesterday (date.today() - 1 day).
    today = date.today()
    yesterday = today - timedelta(days=1)
    raw_max_date = pd.to_datetime(sample_sales_df["date"]).max().date()
    days_diff = (yesterday - raw_max_date).days
    shift_days = (days_diff // 7) * 7
    shifted_end = raw_max_date + timedelta(days=shift_days)

    # Bulk insert historical sales for the 8 ATC medicines
    price_by_mid = {mid: m.selling_price for mid, m in med_id_map.items()}
    sample_dates = pd.to_datetime(sample_sales_df["date"]) + pd.Timedelta(days=shift_days)
    sales_payload = []
    for dt_val, mid, units, so in zip(
        sample_dates.dt.date,
        sample_sales_df["medicine_id"].astype(int),
        sample_sales_df["units_sold"].astype(float),
        sample_sales_df["stockout"].astype(int),
    ):
        u_price = price_by_mid[mid]
        sales_payload.append(
            {
                "date": dt_val,
                "medicine_id": mid,
                "units_sold": units,
                "stockout": so,
                "unit_price": u_price,
                "total_amount": round(units * u_price, 2),
                "recorded_by": None,
            }
        )

    # Seed 180 days of daily sales for medicines 9..20 ending on shifted_end
    rng = np.random.default_rng(42)
    extra_dates = [shifted_end - timedelta(days=d) for d in range(179, -1, -1)]
    for mid in range(9, 21):
        base_rate = float(rng.uniform(2.5, 9.0))
        u_price = price_by_mid[mid]
        for dt_val in extra_dates:
            wk_factor = 1.15 if dt_val.weekday() in (0, 4, 5) else 0.92
            units = float(max(0, int(rng.poisson(base_rate * wk_factor))))
            sales_payload.append(
                {
                    "date": dt_val,
                    "medicine_id": mid,
                    "units_sold": units,
                    "stockout": 0,
                    "unit_price": u_price,
                    "total_amount": round(units * u_price, 2),
                    "recorded_by": None,
                }
            )

    db.bulk_insert_mappings(Sale, sales_payload)
    db.flush()

    # 5. Batches (shifted sample batches + extra medicine batches + near-expiry/expired examples)
    owner_user = db.query(User).filter(User.username == "owner").first()
    owner_id = owner_user.user_id if owner_user else None

    for row in sample_batches_df.itertuples(index=False):
        mid = int(row.medicine_id)
        med = med_id_map[mid]
        exp_dt = date.fromisoformat(str(row.expiry_date)) + timedelta(days=shift_days)
        status = "expired" if exp_dt < today else "active"
        batch = MedicineBatch(
            medicine_id=mid,
            supplier_id=med.supplier_id,
            batch_no=str(row.batch_no),
            quantity=int(row.quantity),
            cost_price=med.cost_price,
            expiry_date=exp_dt,
            received_date=today - timedelta(days=45),
            status=status,
        )
        db.add(batch)
        db.flush()
        db.add(
            Purchase(
                supplier_id=med.supplier_id,
                medicine_id=mid,
                batch_id=batch.batch_id,
                batch_no=batch.batch_no,
                quantity=batch.quantity,
                unit_cost=med.cost_price,
                expiry_date=batch.expiry_date,
                purchase_date=batch.received_date,
                notes="Initial seeded stock",
                created_by=owner_id,
            )
        )

    # Extra batches for medicines 9..20 (mix of red, amber, ok)
    b_counter = 100
    for mid in range(9, 21):
        med = med_id_map[mid]
        offsets = [18, 120] if mid % 3 == 0 else ([55, 240] if mid % 2 == 0 else [210, 400])
        for idx_o, days_ahead in enumerate(offsets):
            b_counter += 1
            qty = int(rng.integers(12, 95)) if idx_o == 0 else int(rng.integers(30, 140))
            # Keep a couple of medicines intentionally low stock so reorder recommendations trigger!
            if mid in (10, 14, 18):
                qty = 3 if idx_o == 0 else 4
            exp_dt = today + timedelta(days=days_ahead)
            batch = MedicineBatch(
                medicine_id=mid,
                supplier_id=med.supplier_id,
                batch_no=f"B{b_counter:04d}",
                quantity=qty,
                cost_price=med.cost_price,
                expiry_date=exp_dt,
                received_date=today - timedelta(days=30),
                status="active",
            )
            db.add(batch)
            db.flush()
            db.add(
                Purchase(
                    supplier_id=med.supplier_id,
                    medicine_id=mid,
                    batch_id=batch.batch_id,
                    batch_no=batch.batch_no,
                    quantity=batch.quantity,
                    unit_cost=med.cost_price,
                    expiry_date=batch.expiry_date,
                    purchase_date=batch.received_date,
                    notes="Initial seeded stock",
                    created_by=owner_id,
                )
            )

    # Add 1 explicitly expired batch + 2 historical expiry return/disposal logs for dashboard profit impact
    exp_med = med_id_map[4]
    expired_batch = MedicineBatch(
        medicine_id=exp_med.medicine_id,
        supplier_id=exp_med.supplier_id,
        batch_no="B0998",
        quantity=14,
        cost_price=exp_med.cost_price,
        expiry_date=today - timedelta(days=12),
        received_date=today - timedelta(days=200),
        status="expired",
    )
    db.add(expired_batch)
    db.flush()

    ret_med = med_id_map[7]
    returned_batch = MedicineBatch(
        medicine_id=ret_med.medicine_id,
        supplier_id=ret_med.supplier_id,
        batch_no="B0999",
        quantity=0,
        cost_price=ret_med.cost_price,
        expiry_date=today + timedelta(days=10),
        received_date=today - timedelta(days=180),
        status="returned",
    )
    db.add(returned_batch)
    db.flush()
    db.add(
        ExpiryAction(
            batch_id=returned_batch.batch_id,
            medicine_id=ret_med.medicine_id,
            action_type="returned",
            quantity=12,
            unit_cost=ret_med.cost_price,
            total_value=round(12 * ret_med.cost_price, 2),
            action_date=today - timedelta(days=3),
            notes="Returned near-expiry stock to distributor",
            performed_by=owner_id,
        )
    )
    db.commit()

    # 6. Sync ML model metrics, generate initial forecasts & recommendations
    sync_model_metrics_from_csv(db)

    # Seed 14 past days of forecasts with actual_units filled (using as_of 14 days ago) so charts have actual vs predicted!
    past_cutoff = (shifted_end - timedelta(days=14)).isoformat()
    past_fc, _ = run_and_store_forecasts(db, horizon_days=14, as_of=past_cutoff)
    if not past_fc.empty:
        # Backfill actual_units for those past 14 days
        from .ml_bridge import backfill_actual_units
        backfill_actual_units(db, today=today)

    # Now run current 30-day forecast from latest sales & store reorder recommendations
    fc_df, _ = run_and_store_forecasts(db, horizon_days=30)
    generate_and_store_recommendations(db, fc_df=fc_df, today_str=today.isoformat())

    return {
        "seeded": True,
        "medicines": db.query(Medicine).count(),
        "suppliers": db.query(Supplier).count(),
        "batches": db.query(MedicineBatch).count(),
        "forecasts": db.query(DemandForecast).count(),
    }
