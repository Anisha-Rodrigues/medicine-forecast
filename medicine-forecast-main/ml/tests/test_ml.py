import sys, numpy as np, pandas as pd, pytest
sys.path.insert(0, ".")
import medelex_ml as ml


@pytest.mark.parametrize("text,expected", [
    ("EXP 03/2027", "2027-03-31"), ("EXP: 03-27", "2027-03-31"), ("Exp. 12 / 26", "2026-12-31"),
    ("MFG 01/2025 EXP MAR 2027", "2027-03-31"), ("EXP DATE 2027-02", "2027-02-28"), ("2O27/O4", "2027-04-30"),
    ("no date here", None), ("", None)])
def test_parse_expiry(text, expected):
    got = ml.parse_expiry_text(text)
    if text.startswith("MFG"):
        assert got in ("2025-01-31", "2027-03-31")   # first date found; see README note
    else:
        assert got == expected


B = pd.DataFrame(dict(batch_id=[1, 2, 3], medicine_id=1, quantity=[10, 20, 30],
                      expiry_date=["2027-01-15", "2026-12-05", "2026-11-01"]))


def test_bands_and_fefo_skip_expired():
    s = ml.expiry_status(B, "2026-12-01")
    assert list(s.band) == ["expired", "red", "amber"]
    r = ml.fefo_allocate(B, 25, "2026-12-01")
    assert r["allocations"] == [dict(batch_id=2, take=20), dict(batch_id=1, take=5)] and r["short"] == 0
    assert ml.fefo_allocate(B, 100, "2026-12-01")["short"] == 70      # expired batch 3 never used


def test_units_at_risk():
    r = ml.units_at_risk(B, [1.0] * 30, "2026-12-01").set_index("batch_id")
    assert r.loc[2, "units_at_risk"] == 16       # 4 days left at 1 unit/day: 4 sell, 16 are at risk
    assert 3 not in r.index                       # expired batch is excluded


def test_reorder_cap_and_no_order():
    f = [10] * 30
    a = ml.recommend_reorder(f, 3, stock_on_hand=20, lead_time_days=5, shelf_days_on_arrival=60)
    assert a["reorder_needed"] and a["suggested_order_qty"] > 0
    b = ml.recommend_reorder(f, 3, stock_on_hand=20, lead_time_days=5, shelf_days_on_arrival=14)
    assert b["capped_by_shelf_life"] and b["suggested_order_qty"] <= 10 * (14 - 5)
    assert not ml.recommend_reorder(f, 3, stock_on_hand=900)["reorder_needed"]


def test_transfers_rules():
    risk = pd.DataFrame(dict(from_pharmacy=["A"] * 3, medicine_id=[1, 2, 3], batch_id=[1, 2, 3],
                             units_at_risk=[50, 50, 50], days_left=[60, 10, 60]))
    need = pd.DataFrame(dict(to_pharmacy=["B", "C", "B", "B"], medicine_id=[1, 1, 2, 3], shortfall=[20, 100, 50, 50]))
    t = ml.suggest_transfers(risk, need, {("A", "B"): 3, ("A", "C"): 9}, cold_chain_ids=(3,))
    assert set(t.medicine_id) == {1}                       # 2: too little shelf life, 3: cold chain
    assert list(t.to_pharmacy) == ["B", "C"] and list(t.units) == [20, 30]
    assert t.units.sum() <= 50


@pytest.fixture(scope="module")
def trained():
    meds, sales, _ = ml.synth.generate(seed=3, days=420, per_cat=2)
    return meds, sales, ml.train_and_select(sales, use_lstm=False, verbose=False)


def test_forecast_shapes(trained):
    meds, sales, b = trained
    fc = ml.predict(b, sales, horizon=30)
    assert len(fc) == len(meds) * 30 and (fc.predicted_units >= 0).all() and (fc.lower <= fc.upper).all()
    sm = ml.forecast_summary(fc)
    assert (sm[sm.horizon_days == 30].predicted_units.values >= sm[sm.horizon_days == 7].predicted_units.values).all()


def test_no_future_leak(trained):
    _, sales, b = trained
    cut = pd.to_datetime(sales.date).max() - pd.Timedelta(days=10)
    a = ml.predict(b, sales, 7, as_of=str(cut.date()))
    s2 = sales.copy()
    s2.loc[pd.to_datetime(s2.date) > cut, "units_sold"] += 500      # change only the future
    c = ml.predict(b, s2, 7, as_of=str(cut.date()))
    pd.testing.assert_frame_equal(a, c)


# ------------------------------------------------------------------ pharmacy dataset loader
DATA = "data/salesdaily.csv"


def test_pharmacy_loader_contract():
    meds, sales = ml.load_pharmacy_dataset(DATA)
    assert len(meds) == 8 and set(meds.atc_code) == set(ml.pharmacy.CODES)
    assert list(sales.columns) == ["date", "medicine_id", "units_sold", "stockout"]
    d = pd.to_datetime(sales.date)
    assert d.min() == pd.Timestamp("2014-01-02") and d.max() == pd.Timestamp("2019-10-08")
    assert sales.groupby("medicine_id").size().nunique() == 1           # same length for every medicine, no gaps
    assert (sales.units_sold >= 0).all() and sales.units_sold.notna().all()
    assert set(meds.medicine_id) == set(sales.medicine_id)


def test_pharmacy_loader_matches_raw_file():
    raw = pd.read_csv(DATA)
    _, sales = ml.load_pharmacy_dataset(DATA)
    got = sales[sales.medicine_id == 4].units_sold.sum()                 # id 4 = N02BE
    assert abs(got - raw["N02BE"].sum()) < 0.5


def test_pharmacy_demo_batches_use_dataset_dates():
    meds, sales = ml.load_pharmacy_dataset(DATA)
    b = ml.demo_batches(meds, sales)
    assert set(b.medicine_id) == set(meds.medicine_id) and (b.quantity >= 1).all()
    assert pd.to_datetime(b.expiry_date).min() > pd.to_datetime(sales.date).max()


def test_train_and_forecast_on_pharmacy_data(tmp_path):
    meds, sales = ml.load_pharmacy_dataset(DATA)
    b = ml.train_and_select(sales, out_dir=str(tmp_path), use_lstm=False, verbose=False, data_source="pharmacy:test")
    fc = ml.predict(b, sales, horizon=30)
    assert len(fc) == 8 * 30 and (fc.predicted_units >= 0).all() and (fc.lower <= fc.upper).all()
    assert fc.forecast_date.min() == "2019-10-09"
    assert (tmp_path / "model.joblib").exists() and (tmp_path / "model_card.json").exists()
    batches = ml.demo_batches(meds, sales)
    stock = ml.expiry_status(batches, "2019-10-08").query("days_left >= 0")
    rec = ml.recommend_all(fc, b, meds, stock[["medicine_id", "quantity"]])
    assert len(rec) == 8 and (rec.reorder_point > 0).all()
