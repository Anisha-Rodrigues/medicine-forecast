"""End-to-end demo on the pharmacy dataset: python scripts/demo.py [--lstm] [--synthetic]"""
import sys, time, pandas as pd
sys.path.insert(0, ".")
import medelex_ml as ml

use_lstm = "--lstm" in sys.argv
if "--synthetic" in sys.argv:
    meds, sales, batches = ml.synth.generate(); source = "synthetic"
else:
    meds, sales = ml.load_pharmacy_dataset("data/salesdaily.csv")
    batches = ml.demo_batches(meds, sales); source = "pharmacy:salesdaily.csv"
print(f"{len(meds)} medicines, {len(sales):,} sales rows, {sales.date.min()} to {sales.date.max()}")
t = time.time()
bundle = ml.train_and_select(sales, out_dir="artifacts", use_lstm=use_lstm, data_source=source, val_windows=6)
print(f"trained in {time.time()-t:.0f}s; champions: {bundle['champion']}")
fc = ml.predict(bundle, sales, horizon=30)
print(ml.forecast_summary(fc).head(6).to_string(index=False))
asof = sales.date.max()
unexpired = ml.expiry_status(batches, asof).query("days_left >= 0")
rec = ml.recommend_all(fc, bundle, meds, unexpired[["medicine_id", "quantity"]])
print(rec.to_string(index=False))
fc.to_csv("artifacts/sample_forecast.csv", index=False)
ml.forecast_summary(fc).to_csv("artifacts/sample_forecast_summary.csv", index=False)
rec.to_csv("artifacts/sample_reorder.csv", index=False)
meds.to_csv("artifacts/sample_medicines.csv", index=False)
batches.to_csv("artifacts/sample_batches.csv", index=False)
sales.to_csv("artifacts/sample_sales.csv", index=False)
