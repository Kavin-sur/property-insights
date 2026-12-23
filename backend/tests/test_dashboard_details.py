"""The profile-driven dashboard and extra property details."""

import uuid

from helpers import GOOD, PROFILE, admin, new_user


# ------------------------------------------------------------------ dashboard
def test_a_buyers_dashboard_follows_the_profile():
    c, _ = new_user(profile={**PROFILE, "marital_status": "single", "age_range": "30-34"})
    d = c.get("/api/dashboard").json()
    assert d["intent"] == "buying" and d["primary_action"]["route"] == "predict"
    assert [t["town"] for t in d["towns"]] == ["TAMPINES", "BEDOK"]
    assert all(t["flat_type"] == "4 ROOM" and t["median_price_today"] for t in d["towns"])
    assert d["budget"]["band"] == "S$400,000 to S$600,000"
    assert all(400_000 <= t["median_price_today"] < 600_000 for t in d["budget"]["towns"])
    assert d["eligibility"][0]["title"] == "Buying on your own starts at 35"  # single and under 35
    assert d["upsell"] and d["market"]["locked"] == [5, 10]


def test_older_singles_get_a_different_note_and_sellers_get_seller_help():
    c, _ = new_user(profile={**PROFILE, "marital_status": "single", "age_range": "35-44"})
    assert c.get("/api/dashboard").json()["eligibility"][0]["title"] == "You can buy a resale flat on your own"
    s, _ = new_user(profile={**PROFILE, "intent": "selling"})
    d = s.get("/api/dashboard").json()
    assert d["primary_action"]["open_details"] and not d["eligibility"] and d["budget"] is None
    assert any("Minimum Occupation" in t["title"] for t in d["tips"])


def test_without_flat_types_the_household_size_chooses_one():
    c, _ = new_user(profile={**PROFILE, "flat_types": [], "household_size": "5+"})
    d = c.get("/api/dashboard").json()
    assert d["towns"][0]["flat_type"] == "5 ROOM" and "household of 5+" in d["towns_why"]


def test_gender_does_not_change_the_dashboard():
    a, _ = new_user(profile={**PROFILE, "gender": "female"})
    b, _ = new_user(profile={**PROFILE, "gender": "male"})
    keep = ("primary_action", "towns", "budget", "eligibility", "tips")
    da, db_ = a.get("/api/dashboard").json(), b.get("/api/dashboard").json()
    assert {k: da[k] for k in keep} == {k: db_[k] for k in keep}


def test_premium_dashboards_show_5_and_10_years():
    c, _ = new_user("premium")
    d = c.get("/api/dashboard").json()
    assert [h["years"] for h in d["market"]["horizons"]] == [1, 3, 5, 10] and d["upsell"] is None


# ------------------------------------------------------------------ extra property details
def cats(c):
    return {x["name"]: x for x in c.get("/api/categories").json()["categories"]}


def test_details_adjust_the_estimate_and_are_shown_separately():
    c, _ = new_user()
    k = cats(c)
    kitchen, ac = k["Kitchen renovation"], k["Air-conditioner units"]
    full = next(o for o in kitchen["options"] if o["label"].startswith("Fully"))
    plain = c.post("/api/predictions", json=GOOD).json()
    body = {
        **GOOD,
        "details": [
            {"category_id": kitchen["category_id"], "option_ids": [full["option_id"]], "year_done": 2026},
            {"category_id": ac["category_id"], "option_ids": [ac["options"][0]["option_id"]], "quantity": 3},
        ],
    }
    d = c.post("/api/predictions", json=body).json()
    det = d["details"]
    assert det["model_estimate"] == plain["estimated_price"]
    assert abs(det["total_pct"] - (3.0 + 3 * 0.4)) < 0.05  # kitchen 3% done this year, 3 units at 0.4%
    assert abs(d["estimated_price"] - plain["estimated_price"] * (1 + det["total_pct"] / 100)) <= 1000
    # future: renovations wear off, and the steps still add up from today's price to the future price
    h3 = next(h for h in d["future"][0]["horizons"] if h["years"] == 3)
    assert h3["details_pct"] < det["total_pct"]
    assert any(b["key"] == "details" and b["effect_sgd"] < 0 for b in h3["breakdown"])
    assert abs(d["estimated_price"] + sum(b["effect_sgd"] for b in h3["breakdown"]) - h3["predicted_price"]) < 3000


def test_old_work_counts_for_less_and_the_total_is_capped():
    c, _ = new_user()
    k = cats(c)
    kitchen = k["Kitchen renovation"]
    full = next(o for o in kitchen["options"] if o["label"].startswith("Fully"))
    old = c.post(
        "/api/predictions",
        json={
            **GOOD,
            "details": [{"category_id": kitchen["category_id"], "option_ids": [full["option_id"]], "year_done": 2016}],
        },
    ).json()
    assert abs(old["details"]["total_pct"] - 3.0 * (1 - 10 / 15)) < 0.05  # 10 of 15 useful years used up
    plus = []
    for name in (
        "Kitchen renovation",
        "Bathroom renovation",
        "Flooring",
        "Built-in carpentry",
        "View",
        "Overall condition",
        "Corner unit",
        "Electrical rewiring",
    ):
        cat = k[name]
        best = max(cat["options"], key=lambda o: o["effect_pct"])
        plus.append({"category_id": cat["category_id"], "option_ids": [best["option_id"]], "year_done": 2026})
    ac = k["Air-conditioner units"]
    plus.append({"category_id": ac["category_id"], "option_ids": [ac["options"][0]["option_id"]], "quantity": 6})
    d = c.post("/api/predictions", json={**GOOD, "details": plus}).json()["details"]
    assert d["total_pct"] == 15.0 and d["capped"]


def test_bad_detail_answers_are_refused():
    c, _ = new_user()
    k = cats(c)
    ac, kitchen = k["Air-conditioner units"], k["Kitchen renovation"]
    r = c.post(
        "/api/predictions",
        json={
            **GOOD,
            "details": [
                {"category_id": ac["category_id"], "option_ids": [ac["options"][0]["option_id"]], "quantity": 9}
            ],
        },
    )
    assert r.status_code == 422 and r.json()["field"] == "details"
    r = c.post(
        "/api/predictions",
        json={
            **GOOD,
            "details": [
                {"category_id": kitchen["category_id"], "option_ids": [o["option_id"] for o in kitchen["options"]]}
            ],
        },
    )
    assert r.status_code == 422  # pick one answer for a 'choice' category
    r = c.post(
        "/api/predictions",
        json={
            **GOOD,
            "details": [
                {
                    "category_id": kitchen["category_id"],
                    "option_ids": [kitchen["options"][0]["option_id"]],
                    "year_done": 1970,
                }
            ],
        },
    )
    assert r.status_code == 422  # before the flat was built
    r = c.post("/api/predictions", json={**GOOD, "details": [{"category_id": "nope", "option_ids": ["x"]}]})
    assert r.status_code == 422 and r.json()["code"] == "unknown_detail"


def test_an_admin_category_is_offered_used_and_retired():
    a = admin()
    r = a.post(
        "/api/admin/categories",
        json={
            "name": "Solar panels",
            "group_name": "Fittings and appliances",
            "description": "Owner-installed panels.",
            "input_type": "yesno",
            "life_years": 25,
            "options": [{"label": "Installed", "effect_pct": 0.5}],
        },
    )
    assert r.status_code == 201
    cid, oid = r.json()["category_id"], r.json()["options"][0]["option_id"]
    c, _ = new_user()
    assert "Solar panels" in cats(c)
    d = c.post(
        "/api/predictions", json={**GOOD, "details": [{"category_id": cid, "option_ids": [oid], "year_done": 2026}]}
    ).json()
    pid = d["prediction_id"]
    assert d["details"]["items"][0]["category"] == "Solar panels"
    # editing the adjustment is audited; retiring stops it being offered but keeps what predictions used
    a.put(
        f"/api/admin/categories/{cid}",
        json={
            "name": "Solar panels",
            "group_name": "Fittings and appliances",
            "input_type": "yesno",
            "life_years": 25,
            "options": [{"option_id": oid, "label": "Installed", "effect_pct": 0.8}],
        },
    )
    assert a.patch(f"/api/admin/categories/{cid}", json={"status": "retired"}).json()["status"] == "retired"
    assert "Solar panels" not in cats(c)
    assert c.get(f"/api/predictions/{pid}").json()["details"]["items"][0]["effect_pct"] == 0.5
    listed = {x["name"]: x for x in a.get("/api/admin/categories").json()["categories"]}
    assert listed["Solar panels"]["used"] == 1
    actions = [x["action"] for x in a.get("/api/admin/overview").json()["audit"]]
    assert {"add_category", "edit_category", "retire_category"} <= set(actions)


def test_category_rules_are_checked():
    a = admin()
    base = {
        "name": "Balcony enclosure",
        "group_name": "Renovation",
        "input_type": "choice",
        "options": [{"label": "Enclosed", "effect_pct": 1.0}],
    }
    assert (
        a.post("/api/admin/categories", json={**base, "options": [{"label": "x", "effect_pct": 25}]}).status_code == 422
    )
    assert a.post("/api/admin/categories", json={**base, "input_type": "count"}).status_code == 422  # needs a unit
    assert a.post("/api/admin/categories", json={**base, "name": "Kitchen renovation"}).status_code == 409
    c, _ = new_user()
    assert c.post("/api/admin/categories", json=base).status_code == 403


def test_a_removed_answer_can_be_added_back():
    a = admin()
    body = {"name": f"Test {uuid.uuid4().hex[:6]}", "group_name": "Renovation", "input_type": "choice",
            "options": [{"label": "One", "effect_pct": 1}, {"label": "Two", "effect_pct": 2}]}  # fmt: skip
    cat = a.post("/api/admin/categories", json=body).json()
    one = [o for o in cat["options"] if o["label"] == "One"]
    url = f"/api/admin/categories/{cat['category_id']}"
    assert a.put(url, json={**body, "options": one}).status_code == 200
    r = a.put(url, json={**body, "options": one + [{"label": "Two", "effect_pct": 3}]})
    assert r.status_code == 200
    two = [o for o in r.json()["options"] if o["label"] == "Two"]
    assert len(two) == 1 and two[0]["status"] == "active" and two[0]["effect_pct"] == 3


def test_the_dashboard_counts_flats_not_requests():
    c, _ = new_user("premium")
    c.post("/api/predictions", json=GOOD)
    c.post("/api/predictions", json={**GOOD, "scenario": "slowdown"})
    assert c.get("/api/dashboard").json()["prediction_count"] == 1
