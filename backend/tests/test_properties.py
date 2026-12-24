"""My properties, predicting again and the offer check."""

from helpers import GOOD, admin, new_user, pay

from app.main import categories
from app.properties import stamp_duty, upfront


def renovation() -> dict:
    c = next(x for x in categories.all() if x["input_type"] == "choice" and x["life_years"])
    return {"category_id": c["category_id"], "option_ids": [c["options"][0]["option_id"]], "year_done": 2026}


def keep(c, purpose="own", **extra):
    pred = c.post("/api/predictions", json=GOOD).json()
    r = c.post("/api/properties", json={"prediction_id": pred["prediction_id"], "purpose": purpose, **extra})
    assert r.status_code == 201, r.text
    return pred, r.json()


def test_an_owner_updates_a_flat_and_keeps_earlier_results():
    c, _ = new_user()
    pred, p = keep(c, name="  Our   home ")
    url = f"/api/properties/{p['property_id']}"
    assert p["name"] == "Our home" and p["latest"]["prediction_id"] == pred["prediction_id"] and p["offer"] is None

    same = c.post(url + "/predict", json={}).json()  # predict again with nothing edited
    assert same["latest"]["estimated_price"] == pred["estimated_price"] and same["history"][0]["changed"] == []

    after = c.post(url + "/predict", json={"inputs": GOOD | {"details": [renovation()]}}).json()
    assert after["latest"]["estimated_price"] > pred["estimated_price"]
    assert after["history"][0]["changed"] == ["Extra details"] and after["history"][0]["change"] > 0
    assert len(after["history"]) == 3 and after["inputs"]["details"]
    old = c.get(f"/api/predictions/{pred['prediction_id']}").json()
    assert old["estimated_price"] == pred["estimated_price"] and old["property_id"] == p["property_id"]
    # the address is fixed, whatever is sent
    moved = c.post(url + "/predict", json={"inputs": GOOD | {"address": "406 ANG MO KIO AVE 10"}})
    assert moved.status_code != 200 or moved.json()["inputs"]["address"] == p["inputs"]["address"]


def test_years_follow_the_plan():
    c, _ = new_user()
    _, p = keep(c)
    years = lambda x: [h["years"] for h in x["latest"]["future"][0]["horizons"] if h["available"]]  # noqa: E731
    assert years(p) == [1, 3]
    pay(c)
    assert years(c.get(f"/api/properties/{p['property_id']}").json()) == [1, 3, 5, 10]


def test_a_property_is_private_and_removing_it_keeps_its_predictions():
    c, email = new_user()
    pred, p = keep(c)
    url = f"/api/properties/{p['property_id']}"
    other, _ = new_user()
    assert other.get(url).status_code == other.patch(url, json={"name": "x"}).status_code == 404
    assert other.post(url + "/predict", json={}).status_code == other.delete(url).status_code == 404
    body = {"prediction_id": pred["prediction_id"], "purpose": "own"}
    assert other.post("/api/properties", json=body).status_code == 404
    assert c.post("/api/properties", json=body).json()["property_id"] == p["property_id"]  # a double click adds one
    assert len(c.get("/api/properties").json()) == 1 and len(c.get("/api/dashboard").json()["properties"]) == 1
    assert c.delete(url).status_code == 204 and c.get(url).status_code == 404
    assert c.get(f"/api/predictions/{pred['prediction_id']}").json()["property_id"] is None
    keep(c)
    a = admin()
    uid = next(u["user_id"] for u in a.get("/api/admin/users").json() if u["email"] == email)
    assert a.post(f"/api/admin/users/{uid}/delete", json={"confirm_email": email}).status_code == 200


def test_a_buyer_checks_an_asking_price():
    c, _ = new_user()  # budget 400k to 600k
    pred, p = keep(c, "considering")
    url = f"/api/properties/{p['property_id']}"
    est = pred["estimated_price"]
    o = c.patch(url, json={"asking_price": pred["upper_bound"] + 50_000}).json()["offer"]
    assert o["verdict"] == "above_range" and o["break_even"]["growth_pct"] > 0
    asking, value, low = o["cash"]
    assert asking["cash_gap"] == 0 and value["cash_gap"] == pred["upper_bound"] + 50_000 - est
    assert low["total"] > value["total"] > asking["total"]
    o = c.patch(url, json={"asking_price": est}).json()["offer"]
    assert o["verdict"] == "close" and o["usual_low"] < est < o["usual_high"] and o["difference"] == 0
    assert c.patch(url, json={"asking_price": 599_000}).json()["offer"]["budget"]["fit"] == "within"
    assert c.patch(url, json={"asking_price": 900_000}).json()["offer"]["budget"]["fit"] == "over"
    assert c.patch(url, json={"asking_price": 10}).status_code == 422
    assert c.patch(url, json={"name": " "}).status_code == 422
    assert c.patch(url, json={"asking_price": None}).json()["offer"] is None


def test_buying_costs():
    assert stamp_duty(400_000) == 6_600  # 1,800 + 3,600 + 1,200
    assert stamp_duty(4_500_100) == 209_606  # the example on the IRAS page
    assert upfront(620_000, 600_000) == {
        "value": 600_000,
        "down_payment": 150_000,
        "cash_gap": 20_000,
        "stamp_duty": 13_200,
        "total": 183_200,
    }


def test_premium_compares_properties():
    c, _ = new_user("premium")
    a, _ = keep(c, name="Ours")
    b, _ = keep(c, "considering", name="Next one")
    flats = c.get("/api/compare/flats").json()
    assert {x["label"] for x in flats} == {"Ours", "Next one"}
    r = c.get("/api/compare/saved", params={"id": [a["prediction_id"], b["prediction_id"]]})
    assert r.status_code == 200 and [x["label"] for x in r.json()] == ["Ours", "Next one"]
