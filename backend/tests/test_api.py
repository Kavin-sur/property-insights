"""What visitors can and cannot reach, and the prediction API for signed-in users."""

import pandas as pd
import pytest
from fastapi.testclient import TestClient
from helpers import GOOD, new_user

from app import mrt_effect
from app.main import PROCESSED, app, estimator, town_regions

visitor = TestClient(app)
member, _ = new_user()


def test_meta_has_model_facts_and_sign_up_choices():
    m = visitor.get("/api/meta").json()
    assert m["supported_property_types"] == ["hdb"]
    assert m["mail_mode"] == "demo" and "TAMPINES" in m["towns"]
    assert set(m["profile_choices"]) >= {"age_range", "marital_status", "gender", "intent", "budget_range"}
    assert sum(len(v) for v in m["town_regions"].values()) == len(m["towns"])  # every town has a region


def test_visitors_cannot_enter_an_address_or_predict():
    for path in (
        "/api/addresses?q=406",
        "/api/blocks/520275",
        "/api/scenarios",
        "/api/outlook",
        "/api/categories",
        "/api/dashboard",
    ):
        assert visitor.get(path).status_code == 401, path
    r = visitor.post("/api/predictions", json=GOOD)
    assert r.status_code == 401 and r.json()["code"] == "login_required"


def test_visitors_see_the_fixed_example_which_is_not_stored():
    e = visitor.get("/api/example").json()
    assert e["inputs_used"]["postal_code"] == "520275" and len(e["future"]) == 2
    assert "prediction_id" not in e


def test_search_by_address_and_postal_code():
    hits = member.get("/api/addresses", params={"q": "406 ang mo kio"}).json()
    assert hits[0]["address"] == "406 ANG MO KIO AVE 10"
    pc = hits[0]["postal_code"]
    assert member.get("/api/addresses", params={"q": pc}).json()[0]["address"] == "406 ANG MO KIO AVE 10"


def test_block_details_limit_the_form():
    b = member.get("/api/blocks/275 TAMPINES ST 22").json()
    assert b["postal_code"] == "520275" and "4 ROOM" in b["flat_types"]
    assert all(int(s.split(" TO ")[0]) <= b["highest_floor_recorded"] for s in b["storey_ranges"])


def test_storey_above_block_is_rejected():
    b = member.get("/api/blocks/275 TAMPINES ST 22").json()
    too_high = next(s for s in ["40 TO 42", "49 TO 51"] if int(s.split(" TO ")[0]) > b["highest_floor_recorded"])
    r = member.post("/api/predictions", json={**GOOD, "storey_range": too_high})
    assert r.status_code == 422 and r.json()["field"] == "storey_range"


def test_flat_type_not_in_block_is_rejected():
    b = member.get("/api/blocks/406 ANG MO KIO AVE 10").json()
    missing = next(t for t in ["EXECUTIVE", "5 ROOM", "1 ROOM"] if t not in b["flat_types"])
    r = member.post("/api/predictions", json={**GOOD, "address": "406 ANG MO KIO AVE 10", "flat_type": missing})
    assert r.status_code == 422 and r.json()["field"] == "flat_type"


def test_free_prediction_has_current_and_1_and_3_years():
    r = member.post("/api/predictions", json=GOOD)
    assert r.status_code == 200
    d = r.json()
    assert d["lower_bound"] <= d["estimated_price"] <= d["upper_bound"] and d["coverage_level"] == 0.9
    hs = [h for h in d["future"][0]["horizons"] if h["available"]]
    assert [h["years"] for h in hs] == [1, 3]  # 5 and 10 years need Premium
    assert d["access"]["plan"] == "free" and d["details"] is None
    assert abs(d["baseline_price"] + sum(f["effect_sgd"] for f in d["factors"]) - d["estimated_price"]) < 3000


def test_premium_features_are_enforced_by_the_server():
    r = member.post("/api/predictions", json={**GOOD, "scenario": "higher_rates"})
    assert r.status_code == 403 and r.json()["code"] == "premium_required"
    assert member.get("/api/outlook", params={"scenario": "higher_rates"}).status_code == 403
    p, _ = new_user("premium")
    d = p.post("/api/predictions", json={**GOOD, "scenario": "higher_rates"}).json()
    assert [f["scenario"] for f in d["future"]] == ["baseline", "higher_rates"]
    assert [h["years"] for h in d["future"][0]["horizons"] if h["available"]] == [1, 3, 5, 10]


def test_unsupported_property_type():
    r = member.post("/api/predictions", json={**GOOD, "property_type": "condo"})
    assert r.status_code == 422 and r.json()["code"] == "unsupported_property_type"


def test_unknown_address_is_refused():
    r = member.post("/api/predictions", json={**GOOD, "address": "275 TAMPINES ST 99"})
    assert r.status_code == 422 and r.json()["code"] == "address_not_found"


def test_implausible_floor_area_rejected():
    r = member.post("/api/predictions", json={**GOOD, "floor_area_sqm": 160})
    assert r.status_code == 422 and r.json()["field"] == "floor_area_sqm"


def test_a_prediction_is_readable_only_by_its_owner():
    pid = member.post("/api/predictions", json=GOOD).json()["prediction_id"]
    assert member.get(f"/api/predictions/{pid}").status_code == 200
    other, _ = new_user()
    assert other.get(f"/api/predictions/{pid}").status_code == 404  # same answer as a missing one
    assert visitor.get(f"/api/predictions/{pid}").status_code == 401


def test_the_mrt_gain_is_measured_from_the_sales():
    m = estimator.new_mrt
    assert m["blocks"] >= 30 and m["observed_ci_pct"][0] <= m["observed_pct"] <= m["observed_ci_pct"][1]


def test_no_gain_is_added_when_it_cannot_be_measured():
    tx = pd.read_pickle(PROCESSED / "transactions.pkl")
    early = tx[tx.month < "2018-01"]  # one year of sales: no station has a year of sales on both sides of its opening
    assert mrt_effect.measure(early, estimator.amen)["observed_pct"] == 0


def test_the_pages_get_their_figures_from_the_server():
    m = visitor.get("/api/meta").json()
    s = m["stations"]
    assert 0 <= s["to_come"] <= s["total"] and s["total"] > 0
    assert sorted(t for ts in m["town_regions"].values() for t in ts) == sorted(m["towns"])  # none left out
    ex = visitor.get("/api/example").json()
    d = ex["details_example"]
    assert d["model_estimate"] == ex["estimated_price"] and d["items"]
    assert d["estimated_price"] == pytest.approx(d["model_estimate"] * (1 + d["total_pct"] / 100), abs=1000)


def test_a_new_town_is_still_offered():
    assert town_regions(["BEDOK", "NEW TOWN"]) == {"East": ["BEDOK"], "Other": ["NEW TOWN"]}


def test_announced_mrt_station_adds_observed_gain_from_its_opening_date():
    # 297C Choa Chu Kang Ave 2: about 2.2 km from an MRT today; Choa Chu Kang West (JRL) opens about 0.4 km away in 2028
    b = member.get("/api/blocks/683297").json()
    assert b["dist_mrt_km"] > 2 and b["upcoming_mrt"][0]["name"] == "Choa Chu Kang West"
    body = {**GOOD, "address": "683297", "floor_area_sqm": b["flat_types"]["4 ROOM"]["typical_area"]}
    hz = {h["years"]: h for h in member.post("/api/predictions", json=body).json()["future"][0]["horizons"]}
    assert hz[1]["new_mrt"] is None  # not open yet one year ahead
    gain = next(x for x in hz[3]["breakdown"] if x["key"] == "new_mrt")
    assert hz[3]["new_mrt"]["name"] == "Choa Chu Kang West"
    assert (
        abs(gain["effect_sgd"] / hz[3]["aged_value"] - estimator.new_mrt["observed_pct"] / 100) < 0.003
    )  # the measured gain


def test_stations_opened_since_the_data_ended_count_today():
    # Punggol Coast (opened Dec 2024) is now the nearest station for 270B Punggol Field
    assert member.get("/api/blocks/822270").json()["nearest_mrt"] == "Punggol Coast MRT Station"


def test_outlook_backtest_beats_simple_forecasts():
    bt = visitor.get("/api/meta").json()["model"]["outlook"]["backtest"]
    for y in ("1", "3", "5", "10"):
        assert (
            bt[y]["mean_abs_error_pct"]
            < bt[y]["average_growth_mean_abs_error_pct"]
            < bt[y]["no_change_mean_abs_error_pct"]
        )
