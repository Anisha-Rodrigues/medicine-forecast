"""Train and save a model bundle.

  python scripts/train.py                                   # pharmacy dataset in data/salesdaily.csv (default)
  python scripts/train.py --pharmacy path/to/pharmacy_dataset.zip   # a directory, salesdaily.csv or the zip also work
  python scripts/train.py --sales sales.csv                 # your own long-format sales (see CONTRACT.md)
  python scripts/train.py --synthetic                       # generated demo data (used by the unit tests)
  add --lstm to also train the LSTM and hybrid models (needs torch)

Writes model.joblib, model_metrics.csv, model_card.json and sample_*.csv into --out (default artifacts/).
"""
import argparse, os, sys
import pandas as pd
sys.path.insert(0, ".")
import medelex_ml as ml

ap = argparse.ArgumentParser()
src = ap.add_mutually_exclusive_group()
src.add_argument("--pharmacy", nargs="?", const="data/salesdaily.csv", help="pharmacy dataset (default source)")
src.add_argument("--sales", help="long-format sales csv: date, medicine_id, units_sold [, stockout]")
src.add_argument("--synthetic", action="store_true")
ap.add_argument("--out", default="artifacts")
ap.add_argument("--lstm", action="store_true")
ap.add_argument("--val-windows", type=int, default=6, help="30-day validation windows for choosing champions (default 6)")
a = ap.parse_args()

os.makedirs(a.out, exist_ok=True)
if a.synthetic:
    meds, sales, batches = ml.synth.generate()
    source = "synthetic"
elif a.sales:
    meds, batches, sales = None, None, pd.read_csv(a.sales)
    source = f"csv:{os.path.basename(a.sales)}"
else:
    path = a.pharmacy or "data/salesdaily.csv"
    meds, sales = ml.load_pharmacy_dataset(path)
    batches = ml.demo_batches(meds, sales)
    source = f"pharmacy:{os.path.basename(path.rstrip('/'))}"
if meds is not None:
    for n, d in (("sample_medicines", meds), ("sample_batches", batches), ("sample_sales", sales)):
        d.to_csv(f"{a.out}/{n}.csv", index=False)
b = ml.train_and_select(sales, out_dir=a.out, use_lstm=a.lstm, data_source=source, val_windows=a.val_windows)
print("saved", a.out, "| version", b["version"], "| champions", b["champion"])
