# Medelex ML package (v0.2, pharmacy dataset)

Forecasting, reorder logic, expiry handling and stock redistribution for the Medelex pharmacy system.
Import it straight into the FastAPI backend: `import medelex_ml as ml`. No separate ML service is needed.

## Quick start (10 minutes)
```bash
pip install -r requirements.txt
python -m pytest -q tests                      # 18 tests should pass
python scripts/train.py                        # trains on data/salesdaily.csv (pharmacy dataset), about 15 s
python scripts/backtest.py                     # 12 rolling 30-day windows, the honest accuracy numbers
uvicorn example_router:app --reload            # open http://127.0.0.1:8000/docs
```
`artifacts/` already contains a model trained on the pharmacy dataset and sample CSVs, so you can start integrating first.
**Run `python scripts/train.py` once on your own machine**: the bundled model was trained without XGBoost (it was not installable where this package was prepared), so `model_card.json` lists `ma28, snaive, croston, sba, ridge, rf` only. With `xgboost` installed (it is in requirements.txt) the XGBoost model is included automatically.

## The data
`data/salesdaily.csv` is the pharmacy sales dataset: daily sales, 2014-01-02 to 2019-10-08 (2,106 days, no gaps), for **8 ATC drug groups**: M01AB, M01AE (anti-inflammatories), N02BA, N02BE (analgesics), N05B, N05C (anxiolytics, hypnotics), R03 (airway drugs), R06 (antihistamines). `ml.load_pharmacy_dataset()` converts it to the sales/medicines format in CONTRACT.md (`train.py --pharmacy <dir | salesdaily.csv | the zip>` also works).
What this means for Medelex:
- **Each "medicine" is a drug group, not a product.** Forecasts are demand per group. Per-product reorder needs per-product sales from the real system.
- **Units can be fractional** (the dataset records partial packs), so forecasts and order quantities can be too. `suggested_order_qty` is rounded up.
- **Not in the dataset, so assumed:** lead times (3 or 5 days), shelf life (730 days, 540 for R03), cold chain (none), stockout flags (none), stock batches. The batches in `artifacts/sample_batches.csv` are **generated** by `ml.demo_batches()` and dated around 2019-10-08. Edit `ATC_GROUPS` in `medelex_ml/pharmacy.py` or use the real medicines table.
- Only the daily file is used. The hourly, weekly and monthly files are the same sales at other resolutions.
- `ml.synth` (generated data) is kept for the unit tests and for `--synthetic` runs.

## What to call (details in CONTRACT.md)
| Backend job | Call |
|---|---|
| `/forecasts/run` | `fc = ml.predict(bundle, sales_df, horizon=30)` then store rows in `demand_forecasts`; `ml.forecast_summary(fc)` for 7/30-day totals with ranges |
| `/recommendations` | `ml.recommend_all(fc, bundle, medicines_df, unexpired_stock_df)` then store in `reorder_recommendations` |
| Sales with FEFO | `ml.fefo_allocate(batches_df, qty)` inside the sale transaction |
| Expiry alerts (30/60/90) | `ml.expiry_status(batches_df)` |
| Reading a date from OCR text | `ml.parse_expiry_text(text)` |
| Nightly job (APScheduler) | `ml.predict(...)` then `expiry_status(...)`, and fill `actual_units` for past days |
| Retraining | `python scripts/train.py --sales sales.csv --out artifacts` (the app reloads `model.joblib`) |
Load the bundle once at start-up (`ml.load_bundle("artifacts/model.joblib")`), not per request. `example_router.py` shows the pattern with all of the above.

## How it works
- **Forecast:** daily demand per medicine. Models compared on the same rolling-origin split (`train_and_select(..., val_windows=N)` sets how many 30-day validation windows choose the champion): 28-day average, same-weekday average, Croston, SBA (Croston with a bias correction), Ridge, Random Forest, XGBoost, and optionally LSTM and a hybrid of LSTM and XGBoost (weighted by inverse squared RMSE). The best model is chosen per demand class (smooth, erratic, intermittent, lumpy) on a validation window, then reported on an untouched test window. Models are refitted on all data before saving. Time-ordered split only, no shuffling.
- **Reorder:** safety stock = 1.65 x error spread x sqrt(lead time); reorder point = demand over lead time + safety stock; order quantity fills to 14 days of cover but is capped by what can sell before the new batch expires.
- **Expiry:** bands, FEFO, units at risk. **Redistribution:** greedy nearest-first matching with the shelf-life and cold-chain rules.

## Results on the pharmacy dataset
Backtest: 12 consecutive 30-day windows (the last year of data), models fitted once on the data before the first window, every forecast made only from earlier days. All 8 groups pooled.
| Model | WAPE (daily) | WAPE (7-day totals) | Bias |
|---|---|---|---|
| Random Forest | 0.459 | 0.248 | -0.018 |
| SBA | 0.462 | 0.262 | -0.054 |
| Croston | 0.466 | 0.263 | -0.004 |
| Same weekday | 0.504 | 0.271 | -0.001 |
| 28-day average (baseline) | 0.475 | 0.271 | -0.001 |
| Ridge | 0.484 | 0.274 | +0.099 |
Lower WAPE is better. XGBoost, LSTM and the hybrid are not in this table (not run yet).
**How to read it:** Random Forest beats the 28-day average by about 8 % on weekly totals, the other models are within a few points of the baseline, and the ranking is not stable. On the single 30-day test window written to `model_metrics.csv`, Ridge looked best (0.322 vs 0.376 for the baseline), and across the year it is the worst of the six. With 8 series, one test window means little, so quote the 12-window table, and report the spread rather than a winner. The champion per demand class is chosen on 6 validation windows and currently comes out as SBA / 28-day average, which is not the model that won this backtest. Both facts are honest outputs of a small dataset, not bugs.
These are accuracy numbers for drug-group demand in this dataset. They say nothing yet about per-product demand or other pharmacies.

## Known limits and next steps
1. **8 series only.** Classification into demand classes (smooth, erratic, intermittent, lumpy) leaves 1 to 6 series per class, so champion choice is noisy. Prefer a few global models over per-class champions until there is more data.
2. **LSTM / hybrid not run on this dataset.** On the earlier synthetic data they underperformed XGBoost. Train with `--lstm` (needs `torch`) and compare with `scripts/backtest.py` before claiming a hybrid advantage in the paper.
3. No ARIMA yet (plan item M1-11). Add it for the top series with `statsmodels`. The data has weekly and yearly patterns (airway and antihistamine drugs are seasonal) that the 28-day average, Croston and SBA ignore, since they forecast a flat level.
4. Reorder cap assumes a new delivery has about half the shelf life left (`shelf_life_days // 2`). Replace with the real value from the purchase when you have it.
5. Ranges are 80 % ranges from validation error spread; they are approximate.
6. The dataset has no stockout flag, so zero-sales days from empty shelves cannot be excluded and may bias forecasts low. Zero days are rare here except for N05C (about 68 % of days).
7. `parse_expiry_text` returns the first date it finds. If a pack shows both MFG and EXP dates, pass only the EXP region (YOLOv8 crop) to it.
8. Dates are 2014-2019. `expiry_status` and `fefo_allocate` default to the real current date, so on this sample data pass `today=` the last sale date (`example_router.py` does this with `AS_OF`).
