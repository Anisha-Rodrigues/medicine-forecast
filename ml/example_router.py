"""Example of how Person 2 can call the ML package inside FastAPI (no separate ML service needed).

Replace load_sales() / load_stock() with SQLAlchemy queries. Everything else can stay.
Run:  uvicorn example_router:app --reload     then open /docs
"""
from functools import lru_cache
import pandas as pd
from fastapi import FastAPI, HTTPException
import medelex_ml as ml

app = FastAPI(title="Medelex ML example")
ART = "artifacts"
# The sample data is the 2014-2019 pharmacy dataset, so "today" for expiry is its last sale date.
# In the real backend remove AS_OF and let expiry_status use the real date (today=None).
AS_OF = pd.read_csv(f"{ART}/sample_sales.csv").date.max()


@lru_cache(maxsize=1)
def bundle():
    return ml.load_bundle(f"{ART}/model.joblib")          # load once at start-up


def load_sales() -> pd.DataFrame:                           # TODO: SELECT date, medicine_id, units_sold FROM sales ...
    return pd.read_csv(f"{ART}/sample_sales.csv")


def load_medicines() -> pd.DataFrame:                       # TODO: medicines table
    return pd.read_csv(f"{ART}/sample_medicines.csv")


def load_batches() -> pd.DataFrame:                         # TODO: medicine_batches with quantity > 0
    return pd.read_csv(f"{ART}/sample_batches.csv")


@app.post("/forecasts/run")
def run_forecast(horizon_days: int = 30):
    fc = ml.predict(bundle(), load_sales(), horizon=horizon_days)
    # TODO: store fc rows in demand_forecasts
    return dict(model_version=bundle()["version"], summary=ml.forecast_summary(fc).to_dict("records"))


@app.get("/recommendations")
def recommendations():
    fc = ml.predict(bundle(), load_sales(), horizon=30)
    batches = ml.expiry_status(load_batches(), AS_OF)
    unexpired = batches[batches.days_left >= 0]
    rec = ml.recommend_all(fc, bundle(), load_medicines(), unexpired[["medicine_id", "quantity"]])
    return rec[rec.reorder_needed].to_dict("records")


@app.get("/expiry/alerts")
def expiry_alerts():
    return ml.expiry_status(load_batches(), AS_OF).query("band != 'ok'").to_dict("records")


@app.post("/expiry/parse")
def parse(text: str):
    d = ml.parse_expiry_text(text)
    if d is None:
        raise HTTPException(422, "No date found - ask the user to type it in")
    return dict(expiry_date=d)
