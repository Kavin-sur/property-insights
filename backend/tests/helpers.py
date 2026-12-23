"""Shared helpers: sign up through the real three-step flow, reading the code from the demonstration inbox."""

import re
import uuid

from fastapi.testclient import TestClient

from app import accounts as accounts_module
from app.main import accounts, app

GOOD = {
    "property_type": "hdb",
    "address": "275 TAMPINES ST 22",
    "flat_type": "4 ROOM",
    "floor_area_sqm": 105,
    "storey_range": "07 TO 09",
}
PASSWORD = "secret-123"
PROFILE = {
    "age_range": "30-34",
    "marital_status": "married",
    "gender": "prefer_not_to_say",
    "household_size": "3",
    "intent": "buying",
    "budget_range": "400k_600k",
    "towns": ["TAMPINES", "BEDOK"],
    "flat_types": ["4 ROOM"],
    "marketing_opt_in": False,
}


def latest_code(c: TestClient, email: str) -> str:
    msgs = c.get("/api/demo/inbox", params={"email": email}).json()
    return re.search(r"\b(\d{6})\b", msgs[0]["subject"]).group(1)


def allow_codes() -> None:
    """Clear the per-address and per-client limits between tests (they are in memory)."""
    accounts._sends.clear()
    accounts._failures.clear()


def signup(email: str | None = None, profile: dict | None = None, name: str = "Test User"):
    allow_codes()
    c = TestClient(app)
    email = email or f"user-{uuid.uuid4().hex[:8]}@example.com"
    assert c.post("/api/auth/signup/start", json={"email": email}).status_code == 202
    ticket = c.post("/api/auth/signup/verify", json={"email": email, "code": latest_code(c, email)}).json()[
        "signup_ticket"
    ]
    r = c.post(
        "/api/auth/signup/complete",
        json={
            "signup_ticket": ticket,
            "name": name,
            "password": PASSWORD,
            "profile": profile or PROFILE,
            "accept_terms": True,
        },
    )
    assert r.status_code == 201, r.text
    return c, email


def new_user(plan: str = "free", profile: dict | None = None):
    c, email = signup(profile=profile)
    if plan == "premium":
        assert pay(c).status_code == 200
    return c, email


def pay(c: TestClient, scenario: str = "succeed", key: str | None = None):
    return c.post("/api/subscription", json={"request_key": key or str(uuid.uuid4()), "scenario": scenario})


def admin() -> TestClient:
    allow_codes()
    c = TestClient(app)
    assert (
        c.post("/api/auth/login", json={"email": "admin@example.com", "password": "admin-pass-123"}).status_code == 200
    )
    return c


assert accounts_module.CODE_ATTEMPTS == 5
