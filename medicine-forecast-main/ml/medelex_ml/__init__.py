"""Medelex ML package. Import the functions below from the FastAPI backend."""
from .forecast import train_and_select, load_bundle, predict, predict_model, available_models, forecast_summary, classify_demand
from .reorder import recommend_reorder, recommend_all
from .expiry import parse_expiry_text, expiry_status, fefo_allocate, units_at_risk
from .redistribute import suggest_transfers
from .pharmacy import load_pharmacy_dataset, demo_batches
from . import synth, pharmacy, config

__version__ = "0.2.0"
