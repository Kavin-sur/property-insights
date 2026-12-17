from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)
GOOD = {
    "property_type": "hdb",
    "address": "275 TAMPINES ST 22",
    "flat_type": "4 ROOM",
    "floor_area_sqm": 105,
    "storey_range": "07 TO 09",
}


def test_meta_lists_supported_types_and_scenarios():
    m = client.get("/api/meta").json()
    assert m["supported_property_types"] == ["hdb"]
    assert m["free_horizons"] == [1, 3] and m["horizons"] == [1, 3, 5, 10]
    assert any(s["is_baseline"] for s in m["scenarios"])


def test_search_by_address_and_postal_code():
    hits = client.get("/api/addresses", params={"q": "406 ang mo kio"}).json()
    assert hits and hits[0]["address"] == "406 ANG MO KIO AVE 10"
    pc = hits[0]["postal_code"]
    assert client.get("/api/addresses", params={"q": pc}).json()[0]["address"] == "406 ANG MO KIO AVE 10"


def test_block_details_limit_the_form():
    b = client.get("/api/blocks/275 TAMPINES ST 22").json()
    top = b["highest_floor_recorded"]
    assert all(int(r.split(" TO ")[0]) <= top for r in b["storey_ranges"])
    assert set(b["flat_types"]) <= set(b["all_flat_types"])
    for t in b["flat_types"].values():
        assert t["min_area"] <= t["typical_area"] <= t["max_area"] and t["flat_model"] in t["models"]


def test_storey_above_block_is_rejected():
    b = client.get("/api/blocks/275 TAMPINES ST 22").json()
    too_high = next(
        r for r in ["13 TO 15", "22 TO 24", "43 TO 45"] if int(r.split(" TO ")[0]) > b["highest_floor_recorded"]
    )
    r = client.post("/api/predictions", json={**GOOD, "storey_range": too_high})
    assert r.status_code == 422 and r.json()["code"] == "storey_above_block"


def test_flat_type_not_in_block_is_rejected():
    b = client.get("/api/blocks/406 ANG MO KIO AVE 10").json()
    missing = next(t for t in b["all_flat_types"] if t not in b["flat_types"])
    r = client.post("/api/predictions", json={**GOOD, "address": "406 ANG MO KIO AVE 10", "flat_type": missing})
    assert r.status_code == 422 and r.json()["code"] == "flat_type_not_in_block"


def test_free_prediction_has_current_and_1_3_5_years():
    r = client.post("/api/predictions", json=GOOD)
    assert r.status_code == 200, r.text
    e = r.json()
    assert 0 < e["lower_bound"] <= e["estimated_price"] <= e["upper_bound"]
    assert abs(e["baseline_price"] + sum(f["effect_sgd"] for f in e["factors"]) - e["estimated_price"]) < 2000
    fut = e["future"]
    assert len(fut) == 1 and fut[0]["scenario"] == "baseline"
    hs = [h for h in fut[0]["horizons"] if h["available"]]
    assert [h["years"] for h in hs] == [1, 3]  # 5 and 10 years need Premium
    for h in hs:
        assert h["lower_bound"] < h["predicted_price"] < h["upper_bound"]
        # the breakdown explains the change from today's estimate
        assert abs(sum(x["effect_sgd"] for x in h["breakdown"]) - (h["predicted_price"] - e["estimated_price"])) < 3000
    widths = [(h["upper_bound"] - h["lower_bound"]) / h["predicted_price"] for h in hs]
    assert widths == sorted(widths)  # the range widens with the horizon


def test_premium_features_are_enforced_by_the_server():
    r = client.post("/api/predictions", json={**GOOD, "scenario": "higher_rates"})
    assert r.status_code == 403 and r.json()["code"] == "premium_required"
    assert client.get("/api/outlook", params={"scenario": "higher_rates"}).status_code == 403
    # the old demo header no longer unlocks anything: the plan comes from the signed-in account
    r = client.post("/api/predictions", json={**GOOD, "scenario": "higher_rates"}, headers={"X-Demo-Plan": "premium"})
    assert r.status_code == 403
    premium = TestClient(app)
    premium.post("/api/auth/register", json={"name": "P", "email": "premium-api@example.com", "password": "secret-123"})
    premium.post(
        "/api/subscription", json={"request_key": "8d8f1c4e-0000-4000-8000-000000000001", "scenario": "succeed"}
    )
    p = premium.post("/api/predictions", json={**GOOD, "scenario": "higher_rates"}).json()
    base, high = p["future"]
    assert [h["years"] for h in base["horizons"]] == [1, 3, 5, 10]
    assert (
        high["scenario"] == "higher_rates"
        and high["horizons"][1]["predicted_price"] < base["horizons"][1]["predicted_price"]
    )


def test_unsupported_property_type():
    r = client.post("/api/predictions", json={**GOOD, "property_type": "condo"})
    assert r.status_code == 422 and r.json()["code"] == "unsupported_property_type"


def test_unknown_address_gives_suggestions():
    r = client.post("/api/predictions", json={**GOOD, "address": "275 TAMPINES ST 99"})
    assert r.status_code == 422 and r.json()["code"] == "address_not_found"


def test_implausible_floor_area_rejected():
    r = client.post("/api/predictions", json={**GOOD, "floor_area_sqm": 160})
    assert r.status_code == 422 and r.json()["field"] == "floor_area_sqm"


def test_prediction_readable_only_by_its_guest_session():
    c1 = TestClient(app)
    pid = c1.post("/api/predictions", json=GOOD).json()["prediction_id"]
    assert c1.get(f"/api/predictions/{pid}").status_code == 200
    assert TestClient(app).get(f"/api/predictions/{pid}").status_code == 404  # different session, same ID


def test_announced_mrt_station_adds_observed_gain_from_its_opening_date():
    # 297C Choa Chu Kang Ave 2: about 2.2 km from an MRT today; Choa Chu Kang West (JRL) opens about 0.4 km away in 2028
    b = client.get("/api/blocks/683297").json()
    assert b["dist_mrt_km"] > 2 and b["upcoming_mrt"][0]["name"] == "Choa Chu Kang West"
    body = {
        "property_type": "hdb",
        "address": "683297",
        "flat_type": "4 ROOM",
        "floor_area_sqm": b["flat_types"]["4 ROOM"]["typical_area"],
        "storey_range": "07 TO 09",
    }
    hz = {h["years"]: h for h in client.post("/api/predictions", json=body).json()["future"][0]["horizons"]}
    assert hz[1]["new_mrt"] is None  # not open yet one year ahead
    gain = next(x for x in hz[3]["breakdown"] if x["key"] == "new_mrt")
    assert hz[3]["new_mrt"]["name"] == "Choa Chu Kang West"
    assert (
        abs(gain["effect_sgd"] / hz[3]["aged_value"] - 0.021) < 0.003
    )  # the observed 2.1% gain, not the model's distance effect


def test_stations_opened_since_the_data_ended_count_today():
    # Punggol Coast (opened Dec 2024) is now the nearest station for 270B Punggol Field
    assert client.get("/api/blocks/822270").json()["nearest_mrt"] == "Punggol Coast MRT Station"


def test_outlook_backtest_beats_simple_forecasts():
    bt = client.get("/api/meta").json()["model"]["outlook"]["backtest"]
    for y in ("1", "3", "5", "10"):
        assert (
            bt[y]["mean_abs_error_pct"]
            < bt[y]["average_growth_mean_abs_error_pct"]
            < bt[y]["no_change_mean_abs_error_pct"]
        )


def test_home_page_example_is_not_stored():
    e = client.get("/api/example").json()
    assert e["inputs_used"]["postal_code"] == "520275" and len(e["future"]) == 2
    assert "prediction_id" not in e
