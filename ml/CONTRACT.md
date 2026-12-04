# Medelex ML: data contract (v0.2)

All dates are ISO `YYYY-MM-DD`. Units are packs/strips as sold; the pharmacy dataset records fractional units, which the code accepts (batch quantities for FEFO should be whole). No patient data is used anywhere.

## Inputs

**sales** (one row per medicine per day; days with no sale may be omitted, the code fills them with 0)
| column | type | note |
|---|---|---|
| date | date | |
| medicine_id | int | same id as the `medicines` table |
| units_sold | int | total units sold that day |
| stockout | 0/1 (optional) | 1 if the shelf was empty that day. Those days are excluded from training because 0 sales then does not mean 0 demand |

Needs at least about 10 months of daily history to train (`train_and_select` asserts 300 days). A medicine with fewer than 120 days of history gets a 28-day-average forecast labelled `ma28_fallback`.

**medicines** (for reorder): `medicine_id, lead_time_days, shelf_life_days` (also `name, category, cold_chain`, and `atc_code` for the pharmacy dataset, in the sample file). In the pharmacy dataset a medicine is an ATC drug group; lead time and shelf life are assumptions (see README).

**batches** (for expiry and reorder): `batch_id, medicine_id, quantity, expiry_date`

## Outputs

**`predict(bundle, sales, horizon)`** returns one row per medicine per day, ready for `demand_forecasts`:
`medicine_id, forecast_date, predicted_units, lower, upper, model_name, model_version`
(`lower`/`upper` are an 80 % range). Keep an `actual_units` column in the table and fill it nightly once the day has passed.

**`forecast_summary(fc)`**: `medicine_id, horizon_days (7 or 30), predicted_units, lower, upper, model_name, model_version`. Use this for the dashboard and forecast page.

**`recommend_all(fc, bundle, medicines, stock)`** returns one row per medicine for `reorder_recommendations`:
`medicine_id, avg_daily_demand, reorder_point, safety_stock, stock_position, reorder_needed, suggested_order_qty, capped_by_shelf_life, days_of_cover, model_name, model_version`
`stock` = unexpired batches only (`medicine_id, quantity`).

**`expiry_status(batches, today=None)`** adds `days_left` and `band` (`ok` > 90 days, `amber` 31-90, `red` 0-30, `expired` < 0), earliest expiry first.

**`fefo_allocate(batches, qty)`** returns `{"allocations": [{"batch_id", "take"}], "short": n}`. Expired batches are never used. Call it inside the sale transaction and subtract `take` from each batch.

**`parse_expiry_text(text)`** returns an ISO date (last day of the month) or `None`. If `None`, show a manual date field.

**`units_at_risk(batches_of_one_medicine, daily_forecast)`** adds `units_at_risk` per batch (expected to stay unsold before expiry). **`suggest_transfers(...)`** turns those into pharmacy-to-pharmacy suggestions with status `pending_approval`. Both are optional for the MVP (multi-branch is a stretch goal).

**`model_metrics.csv`** (written by training) has one row per scope/split/model with `mae, rmse, wape, bias, wape_7d`. Load it into `model_metrics` for the performance page. `model_card.json` has the champion model per demand class.

## Rules the code follows
- Expired stock is never sold, allocated, forecast as available, or transferred.
- Redistribution needs: unexpired, at least 30 days left on arrival, not cold-chain, quantity <= min(surplus, shortfall). Always a suggestion; a pharmacist approves.
- Forecasts use only data up to the last sale date (tested: changing future sales does not change the forecast).
