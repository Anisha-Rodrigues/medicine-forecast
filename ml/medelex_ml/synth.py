"""Synthetic pharmacy data for development and testing.

Four demand archetypes mimic real pharmacy behaviour: smooth chronic-care items,
seasonal items (cold/cough in the monsoon), intermittent items and lumpy items.
Nothing here is real patient or pharmacy data.
"""
from __future__ import annotations
import numpy as np, pandas as pd

CATS = ["smooth", "seasonal", "intermittent", "lumpy"]
NAMES = {
    "smooth": ["Metformin 500", "Amlodipine 5", "Atorvastatin 10", "Pantoprazole 40", "Telmisartan 40",
               "Levothyroxine 50", "Paracetamol 650", "Cetirizine 10", "Vitamin D3 60K", "Aspirin 75"],
    "seasonal": ["Cough Syrup", "Azithromycin 500", "ORS Sachet", "Antihistamine Syrup", "Nasal Decongestant",
                 "Ibuprofen 400", "Throat Lozenges", "Zinc 50", "Vitamin C 500", "Anti-malarial Tab"],
    "intermittent": ["Insulin Glargine", "Cefixime 200", "Clopidogrel 75", "Ofloxacin Drops", "Montelukast 10",
                     "Hydroxyzine 25", "Prednisolone 10", "Ranitidine Inj", "Eye Lubricant", "Antifungal Cream"],
    "lumpy": ["Surgical Gloves Box", "Wound Dressing Pack", "Iron Sucrose Inj", "Rabies Vaccine", "Tetanus Inj",
              "Nebuliser Solution", "Catheter Set", "Oxygen Mask", "BP Monitor Cuff", "Glucose Strips 50"],
}

def generate(seed: int = 7, days: int = 730, end_date: str = "2026-11-29", per_cat: int = 10):
    """Return (medicines, sales, batches) DataFrames."""
    rng = np.random.default_rng(seed)
    dates = pd.date_range(end=end_date, periods=days, freq="D")
    doy = dates.dayofyear.values
    dow = dates.dayofweek.values
    weekday_factor = np.array([1.10, 1.05, 1.00, 1.00, 1.05, 1.15, 0.75])[dow]
    monsoon = np.exp(-0.5 * ((doy - 200) / 35.0) ** 2)    # peak mid-July
    winter = np.exp(-0.5 * ((doy - 15) / 25.0) ** 2)
    meds, rows = [], []
    mid = 1
    for cat in CATS:
        for k in range(per_cat):
            base = {"smooth": rng.uniform(6, 30), "seasonal": rng.uniform(4, 20),
                    "intermittent": rng.uniform(0.25, 1.0), "lumpy": rng.uniform(0.3, 1.2)}[cat]
            if cat == "smooth":
                lam = base * weekday_factor * (1 + 0.0004 * np.arange(days) * rng.uniform(-1, 1))
                y = rng.poisson(lam)
            elif cat == "seasonal":
                lam = base * weekday_factor * (0.5 + 1.6 * monsoon + 0.8 * winter)
                y = rng.poisson(lam)
            elif cat == "intermittent":
                y = rng.poisson(base * weekday_factor)
            else:
                occ = rng.random(days) < min(0.35, base / 4)
                y = np.where(occ, rng.integers(3, 18, size=days), 0)
            stockout = (rng.random(days) < 0.01).astype(int)
            y = np.where(stockout == 1, 0, y)
            meds.append(dict(medicine_id=mid, name=NAMES[cat][k], category=cat,
                             lead_time_days=int(rng.choice([2, 3, 5, 7])),
                             shelf_life_days=int(rng.choice([365, 540, 730])),
                             unit_cost=round(float(rng.uniform(2, 180)), 2),
                             cold_chain=int(NAMES[cat][k] in ("Insulin Glargine", "Rabies Vaccine", "Tetanus Inj"))))
            rows.append(pd.DataFrame(dict(date=dates, medicine_id=mid, units_sold=y.astype(int), stockout=stockout)))
            mid += 1
    medicines = pd.DataFrame(meds)
    sales = pd.concat(rows, ignore_index=True)
    # current stock: 1-3 batches per medicine with different expiry dates
    today = pd.Timestamp(end_date)
    brows, bid = [], 1
    for _, m in medicines.iterrows():
        daily = sales[(sales.medicine_id == m.medicine_id)].units_sold.tail(60).mean()
        for _ in range(int(rng.integers(1, 4))):
            left = int(rng.choice([20, 45, 80, 150, 300, 500]))
            qty = max(1, int(daily * rng.uniform(1, 25)))
            brows.append(dict(batch_id=bid, medicine_id=int(m.medicine_id), batch_no=f"B{bid:04d}",
                              quantity=qty, expiry_date=(today + pd.Timedelta(days=left)).date().isoformat()))
            bid += 1
    return medicines, sales, pd.DataFrame(brows)
