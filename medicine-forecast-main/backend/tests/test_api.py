from datetime import date, timedelta
from tests.conftest import auth_headers


def test_health_and_seeded_counts(test_client):
    res = test_client.get("/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"
    assert res.json()["model_version"]

    owner_hdr = auth_headers(test_client, "owner", "owner123")
    meds = test_client.get("/medicines", headers=owner_hdr)
    sups = test_client.get("/suppliers", headers=owner_hdr)
    assert meds.status_code == 200 and len(meds.json()) == 20
    assert sups.status_code == 200 and len(sups.json()) == 3


def test_auth_roles_and_guard(test_client):
    bad = test_client.post("/auth/login", json={"username": "owner", "password": "wrong"})
    assert bad.status_code == 401

    staff_hdr = auth_headers(test_client, "staff", "staff123")
    me = test_client.get("/auth/me", headers=staff_hdr)
    assert me.status_code == 200 and me.json()["role"] == "staff"

    # Staff cannot create users, medicines, suppliers, or run forecasts (owner only)
    forbidden = test_client.post(
        "/auth/users",
        headers=staff_hdr,
        json={"username": "newstaff", "full_name": "Test", "password": "pw123", "role": "staff"},
    )
    assert forbidden.status_code == 403
    assert test_client.get("/auth/users", headers=staff_hdr).status_code == 403
    assert test_client.post("/medicines", headers=staff_hdr, json={"name": "BlockedMed", "category": "test"}).status_code == 403
    assert test_client.post("/suppliers", headers=staff_hdr, json={"name": "BlockedSup"}).status_code == 403
    assert test_client.post("/forecasts/run?horizon_days=7", headers=staff_hdr).status_code == 403

    # Owner can list and create user accounts
    users_res = test_client.get("/auth/users", headers=owner_hdr if False else auth_headers(test_client, "owner", "owner123"))
    assert users_res.status_code == 200 and len(users_res.json()) >= 2


def test_purchase_and_fefo_sale_split_and_rollback(test_client):
    owner_hdr = auth_headers(test_client, "owner", "owner123")
    staff_hdr = auth_headers(test_client, "staff", "staff123")

    # Create a dedicated test medicine
    med_res = test_client.post(
        "/medicines",
        headers=owner_hdr,
        json={
            "name": "Test FEFO Amox 250",
            "category": "antibiotic",
            "atc_code": "J01CA04",
            "unit": "strip",
            "lead_time_days": 3,
            "shelf_life_days": 365,
            "cold_chain": 0,
            "cost_price": 40.0,
            "selling_price": 65.0,
        },
    )
    assert med_res.status_code == 201, med_res.text
    mid = med_res.json()["medicine_id"]

    today = date.today()
    # Batch 1 expires sooner (15 days), Batch 2 expires later (90 days)
    p1 = test_client.post(
        "/purchases",
        headers=staff_hdr,
        json={
            "medicine_id": mid,
            "batch_no": "FEFO-EARLY",
            "quantity": 5,
            "unit_cost": 40.0,
            "expiry_date": (today + timedelta(days=15)).isoformat(),
        },
    )
    p2 = test_client.post(
        "/purchases",
        headers=staff_hdr,
        json={
            "medicine_id": mid,
            "batch_no": "FEFO-LATE",
            "quantity": 10,
            "unit_cost": 40.0,
            "expiry_date": (today + timedelta(days=90)).isoformat(),
        },
    )
    assert p1.status_code == 201 and p2.status_code == 201

    # Expired purchase must be rejected
    p_exp = test_client.post(
        "/purchases",
        headers=staff_hdr,
        json={
            "medicine_id": mid,
            "batch_no": "FEFO-EXPIRED",
            "quantity": 5,
            "expiry_date": (today - timedelta(days=2)).isoformat(),
        },
    )
    assert p_exp.status_code == 400

    # Sell 7 units: must take 5 from FEFO-EARLY and 2 from FEFO-LATE
    sale = test_client.post(
        "/sales",
        headers=staff_hdr,
        json={"medicine_id": mid, "quantity": 7},
    )
    assert sale.status_code == 201, sale.text
    allocs = sale.json()["allocations"]
    assert [(a["batch_no"], a["take"]) for a in allocs] == [("FEFO-EARLY", 5), ("FEFO-LATE", 2)]

    # Attempt to sell 20 units (only 8 remain): must fail & roll back cleanly
    over_sale = test_client.post(
        "/sales",
        headers=staff_hdr,
        json={"medicine_id": mid, "quantity": 20},
    )
    assert over_sale.status_code == 400

    med_after = test_client.get(f"/medicines/{mid}", headers=staff_hdr)
    assert med_after.json()["total_unexpired_stock"] == 8


def test_expiry_alerts_parse_and_action(test_client):
    owner_hdr = auth_headers(test_client, "owner", "owner123")

    sups = test_client.get("/suppliers", headers=owner_hdr).json()
    assert all("Kankanady" in (s.get("address") or "") and "Mangaluru" in (s.get("address") or "") for s in sups)

    alerts = test_client.get("/expiry/alerts", headers=owner_hdr)
    assert alerts.status_code == 200
    assert len(alerts.json()) > 0
    bands = {a["ui_band"] for a in alerts.json()}
    assert "expired" in bands or "red" in bands

    # Eligible expired batch has supplier details & can be returned
    eligible_expired = next((a for a in alerts.json() if a["ui_band"] == "expired" and a["return_eligible"]), None)
    assert eligible_expired is not None
    assert eligible_expired["supplier_name"]
    assert eligible_expired["supplier_phone"]
    assert eligible_expired["supplier_address"]

    act = test_client.post(
        f"/expiry/batches/{eligible_expired['batch_id']}/action",
        headers=owner_hdr,
        json={"action_type": "returned", "notes": "Distributor return test"},
    )
    assert act.status_code == 200
    assert act.json()["remaining_quantity"] == 0
    assert act.json()["return_id"] is not None

    # Ineligible expired batch (Radha Medicals doesn't accept post-expiry returns) must be rejected
    ineligible = next((a for a in alerts.json() if not a["return_eligible"]), None)
    assert ineligible is not None
    bad_ret = test_client.post(
        f"/expiry/batches/{ineligible['batch_id']}/action",
        headers=owner_hdr,
        json={"action_type": "returned"},
    )
    assert bad_ret.status_code == 400

    returns_res = test_client.get("/expiry/returns", headers=owner_hdr)
    assert returns_res.status_code == 200 and len(returns_res.json()) >= 1

    rot = test_client.get("/stock-rotation", headers=owner_hdr)
    assert rot.status_code == 200
    assert all(r["days_left"] >= 0 for r in rot.json())

    parsed = test_client.post("/expiry/parse", headers=owner_hdr, json={"text": "EXP 03/2027"})
    assert parsed.status_code == 200
    assert parsed.json()["expiry_date"] == "2027-03-31"

    bad_parse = test_client.post("/expiry/parse", headers=owner_hdr, json={"text": "no date"})
    assert bad_parse.status_code == 422


def test_inventory_csv_import(test_client):
    staff_hdr = auth_headers(test_client, "staff", "staff123")
    exp = (date.today() + timedelta(days=180)).isoformat()
    csv_bytes = f"medicine_id,batch_no,quantity,expiry_date\n1,CSV-B01,25,{exp}\n".encode("utf-8")
    res = test_client.post(
        "/inventory/import-csv",
        headers=staff_hdr,
        files={"file": ("batches.csv", csv_bytes, "text/csv")},
    )
    assert res.status_code == 200, res.text
    assert res.json()["imported_batches"] == 1


def test_forecasts_recommendations_and_dashboard(test_client):
    owner_hdr = auth_headers(test_client, "owner", "owner123")
    staff_hdr = auth_headers(test_client, "staff", "staff123")

    run_res = test_client.post("/forecasts/run?horizon_days=30", headers=owner_hdr)
    assert run_res.status_code == 200, run_res.text
    assert run_res.json()["forecast_rows_stored"] >= 20 * 30

    fc = test_client.get("/forecasts?medicine_id=1&horizon_days=7", headers=staff_hdr)
    assert fc.status_code == 200
    fc_data = fc.json()
    assert len(fc_data["summary"]) == 1
    assert fc_data["summary"][0]["horizon_days"] == 7
    assert "sba" in fc_data["available_models"] and "croston" in fc_data["available_models"]
    assert isinstance(fc_data["model_assignments"], dict)

    cmp_res = test_client.get("/forecasts/compare?medicine_id=1&horizon_days=7", headers=owner_hdr)
    assert cmp_res.status_code == 200
    assert "sba" in cmp_res.json()["models"] and "croston" in cmp_res.json()["models"]

    recs = test_client.get("/recommendations", headers=owner_hdr)
    assert recs.status_code == 200 and len(recs.json()) > 0
    rec_id = recs.json()[0]["recommendation_id"]

    # Staff forbidden to accept or send recommendation
    assert test_client.post(f"/recommendations/{rec_id}/accept", headers=staff_hdr).status_code == 403
    assert test_client.post(f"/recommendations/{rec_id}/send", headers=staff_hdr).status_code == 403

    # Owner can accept and send recommendation to staff, then staff receives it
    acc = test_client.post(f"/recommendations/{rec_id}/accept", headers=owner_hdr)
    assert acc.status_code == 200 and acc.json()["status"] == "accepted"

    sent = test_client.post(f"/recommendations/{rec_id}/send", headers=owner_hdr)
    assert sent.status_code == 200 and sent.json()["sent_to_staff"] is True

    recv = test_client.post(f"/recommendations/{rec_id}/receive", headers=staff_hdr, json={"staff_note": "PO placed"})
    assert recv.status_code == 200 and recv.json()["staff_acknowledged"] is True

    metrics = test_client.get("/model-metrics", headers=owner_hdr)
    assert metrics.status_code == 200 and len(metrics.json()["metrics"]) > 0

    dash = test_client.get("/dashboard", headers=owner_hdr)
    assert dash.status_code == 200
    data = dash.json()
    assert "profit_impact" in data
    assert data["profit_impact"]["current_total_stock_value"] > 0
    assert "stock_expiring_90d_value" in data["profit_impact"]
    assert "expired_and_returned_this_month_value" in data["profit_impact"]
    assert "top_10_percent" in data
    assert data["top_10_percent"]["top_count"] >= 2
    assert len(data["top_10_percent"]["items"]) == data["top_10_percent"]["top_count"]
