"""Loader for the pharmacy sales dataset (salesdaily.csv and friends).

The dataset is wide: one row per day, one column per ATC drug group (M01AB, M01AE, N02BA,
N02BE, N05B, N05C, R03, R06), 2014-01-02 .. 2019-10-08. Medelex wants one row per medicine
per day, so this module melts it into the format in CONTRACT.md.

IMPORTANT, read before using the numbers:
  * Each "medicine" here is an ATC *group* (for example N02BE = paracetamol-type products),
    not a single product or strength. Forecasts are demand per group.
  * Units are as recorded in the dataset and can be fractional (partial packs / dose units).
  * The dataset has no batches, lead times, shelf lives, cold-chain flags or stockout flags.
    Lead time and shelf life below are ASSUMPTIONS, and the demo batches are generated.
    Replace them with real values from the Medelex medicines table before trusting reorder output.
"""
from __future__ import annotations
import io, os, zipfile
import numpy as np, pandas as pd

# code -> (display name, therapeutic group, lead_time_days, shelf_life_days)   # last two are assumptions
ATC_GROUPS = {
    "M01AB": ("Acetic acid NSAIDs (M01AB)", "anti-inflammatory", 3, 730),
    "M01AE": ("Propionic acid NSAIDs (M01AE)", "anti-inflammatory", 3, 730),
    "N02BA": ("Salicylic acid analgesics (N02BA)", "analgesic", 3, 730),
    "N02BE": ("Paracetamol-type analgesics (N02BE)", "analgesic", 3, 730),
    "N05B": ("Anxiolytics (N05B)", "psycholeptic", 5, 730),
    "N05C": ("Hypnotics and sedatives (N05C)", "psycholeptic", 5, 730),
    "R03": ("Obstructive airway disease drugs (R03)", "respiratory", 3, 540),
    "R06": ("Systemic antihistamines (R06)", "respiratory", 3, 730),
}
CODES = list(ATC_GROUPS)


def _read_daily(path: str) -> pd.DataFrame:
    """Accept a directory, a salesdaily.csv path, or the original zip file."""
    if os.path.isdir(path):
        path = os.path.join(path, "salesdaily.csv")
    if path.lower().endswith(".zip"):
        with zipfile.ZipFile(path) as z:
            name = next(n for n in z.namelist() if n.endswith("salesdaily.csv"))
            return pd.read_csv(io.BytesIO(z.read(name)))
    return pd.read_csv(path)


def load_pharmacy_dataset(path: str = "data/salesdaily.csv"):
    """Return (medicines, sales) in the Medelex contract format.

    sales     : date, medicine_id, units_sold, stockout   (stockout is always 0: not in the data)
    medicines : medicine_id, name, category, atc_code, lead_time_days, shelf_life_days, cold_chain
    """
    raw = _read_daily(path)
    missing = [c for c in ["datum"] + CODES if c not in raw.columns]
    if missing:
        raise ValueError(f"not the expected daily file, missing columns: {missing}")
    raw["date"] = pd.to_datetime(raw["datum"], format="%m/%d/%Y")
    raw = raw.drop_duplicates("date").sort_values("date")
    full = pd.date_range(raw.date.min(), raw.date.max(), freq="D")
    raw = raw.set_index("date").reindex(full)           # a missing day becomes 0 sales, as in the contract
    raw.index.name = "date"
    meds, rows = [], []
    for i, code in enumerate(CODES, start=1):
        name, cat, lead, shelf = ATC_GROUPS[code]
        meds.append(dict(medicine_id=i, name=name, category=cat, atc_code=code,
                         lead_time_days=lead, shelf_life_days=shelf, cold_chain=0))
        y = pd.to_numeric(raw[code], errors="coerce").fillna(0.0).clip(lower=0.0).round(3)
        rows.append(pd.DataFrame(dict(date=full.strftime("%Y-%m-%d"), medicine_id=i,
                                      units_sold=y.values, stockout=0)))
    return pd.DataFrame(meds), pd.concat(rows, ignore_index=True)


def demo_batches(medicines: pd.DataFrame, sales: pd.DataFrame, seed: int = 7) -> pd.DataFrame:
    """Generated stock batches for demos, dated relative to the LAST SALE DATE (not today).

    The dataset ends in 2019, so batches are placed around that date. Real batches come from the
    Medelex database; this exists only so expiry, FEFO and reorder can be shown end to end.
    """
    rng = np.random.default_rng(seed)
    end = pd.to_datetime(sales.date).max()
    rows, bid = [], 1
    for m in medicines.itertuples():
        daily = float(sales[sales.medicine_id == m.medicine_id].units_sold.tail(60).mean())
        for _ in range(int(rng.integers(1, 4))):
            left = int(rng.choice([20, 45, 80, 150, 300, 500]))
            qty = max(1, int(daily * rng.uniform(1, 25)))
            rows.append(dict(batch_id=bid, medicine_id=int(m.medicine_id), batch_no=f"B{bid:04d}", quantity=qty,
                             expiry_date=(end + pd.Timedelta(days=left)).date().isoformat()))
            bid += 1
    return pd.DataFrame(rows)
