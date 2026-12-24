"""FastAPI application: current and future price prediction for HDB resale flats.

Run:  uvicorn app.main:app --reload        (from the backend folder)
Docs: http://localhost:8000/docs

Who can do what (the server decides from the signed-in account; the interface only reflects it)
- Unregistered visitors see the landing, features and pricing pages and an example prediction. They cannot enter
  an address: every address lookup and prediction needs an account, so the data cannot be scraped anonymously.
- Creating an account needs a verified email address (see accounts.py) and a short profile that shapes the
  dashboard.
- Registered users have a dashboard, predict prices (with optional extra property details), see 1 and 3-year
  predictions and save predictions.
- Premium users (simulated payment) also get 5 and 10-year predictions, economic scenarios, the economic factor
  breakdown, comparisons and PDF reports.
- Admins manage accounts and the extra property detail categories, and read usage figures and the record of the
  automatic data updates. They do not train or publish models: the monthly update does that by itself
  (updater.py), and publishes a new model only when it passes its checks.
The first admin is created from the ADMIN_EMAIL and ADMIN_PASSWORD environment variables.
"""

from __future__ import annotations

import copy
import os
import secrets
import threading
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import details as detail_rules
from . import mailer, settings
from .accounts import (
    AGE_RANGES,
    BUDGETS,
    CODE_ATTEMPTS,
    CODE_MINUTES,
    GENDERS,
    HOUSEHOLD,
    INTENTS,
    MARITAL,
    MAX_TOWNS,
    AccountProblem,
    AccountStore,
)
from .dashboard import Dashboard
from .details import MAX_OPTION_PCT, TOTAL_CAP_PCT, CategoryStore, DetailProblem
from .estimator import Estimator, ValidationProblem
from .insights import TownStats
from .properties import PropertyStore, offer_check
from .report import build_report
from .schemas import (
    AdminUserDelete,
    AdminUserEdit,
    AdminUserUpdate,
    CategoryIn,
    CategoryStatus,
    DeleteAccount,
    EmailOnly,
    LabelUpdate,
    LoginRequest,
    PasswordChange,
    PredictionRequest,
    ProfileUpdate,
    PropertyCreate,
    PropertyPredict,
    PropertyUpdate,
    ResetPassword,
    SaveRequest,
    SignupComplete,
    SignupVerify,
    SubscribeRequest,
)
from .store import PredictionStore, SaveProblem, open_db, summary
from .updater import SGT, Schedule, Updater

ROOT = Path(__file__).resolve().parents[1]
ARTIFACTS = ROOT / "artifacts"
PROCESSED = ROOT / "data" / "processed"
FRONTEND = ROOT.parent / "frontend" / "dist"
SESSION_COOKIE = "pi_session"
BROWSER_COOKIE = "pi_browser"  # demonstration mode only: whose on-screen inbox this is

app = FastAPI(title="Property Insights API", version="0.4.0")
estimator = Estimator()
towns = TownStats(PROCESSED, estimator.index_factor, estimator.meta()["today"]["label"])
dashboard = Dashboard(towns)
_conn, _lock = open_db(Path(os.environ.get("APP_DB", ROOT / "data" / "app.sqlite3")))
accounts = AccountStore(_conn, _lock)  # first: the other tables reference app_user
store = PredictionStore(_conn, _lock)
properties = PropertyStore(store._conn, store._lock)
categories = CategoryStore(_conn, _lock)
updater = Updater(_conn, _lock)
_model_lock = threading.Lock()
_example: dict | None = None


def reload_models() -> None:
    """Called after the automatic update publishes: new predictions use the new data and models at once."""
    global estimator, towns, dashboard, _example
    with _model_lock:
        estimator = Estimator()
        towns = TownStats(PROCESSED, estimator.index_factor, estimator.meta()["today"]["label"])
        dashboard = Dashboard(towns)
        _example = None


schedule = Schedule(updater, reload_models)

if os.environ.get("ADMIN_EMAIL") and os.environ.get("ADMIN_PASSWORD"):
    accounts.ensure_admin(
        os.environ["ADMIN_EMAIL"], os.environ["ADMIN_PASSWORD"], os.environ.get("ADMIN_NAME", "Admin")
    )


# ------------------------------------------------------------------ errors
def problem(status: int, code: str, message: str, field: str | None = None) -> JSONResponse:
    return JSONResponse(
        status_code=status, content={"code": code, "message": message, "field": field, "suggestions": []}
    )


@app.exception_handler(ValidationProblem)
async def _invalid(_: Request, exc: ValidationProblem):
    return JSONResponse(
        status_code=exc.status,
        content={"code": exc.code, "message": exc.message, "field": exc.field, "suggestions": exc.suggestions},
    )


@app.exception_handler(AccountProblem)
async def _account(_: Request, exc: AccountProblem):
    return problem(exc.status, exc.code, exc.message, exc.field)


@app.exception_handler(SaveProblem)
async def _save(_: Request, exc: SaveProblem):
    return problem(exc.status, exc.code, exc.message)


@app.exception_handler(DetailProblem)
async def _detail(_: Request, exc: DetailProblem):
    return problem(exc.status, exc.code, exc.message, exc.field)


# ------------------------------------------------------------------ request checks
@app.middleware("http")
async def same_origin_writes(request: Request, call_next):
    """Refuse cross-site writes. Cookies are SameSite=Lax as well; this also covers older browsers."""
    if request.method in {"POST", "PUT", "PATCH", "DELETE"} and request.url.path.startswith("/api/"):
        origin = request.headers.get("origin")
        if origin:
            host = request.headers.get("x-forwarded-host") or request.headers.get("host", "")
            if urlsplit(origin).netloc != host:
                return problem(403, "cross_site_request", "Requests from other websites are not accepted.")
    response = await call_next(request)
    if request.url.path.startswith("/api/"):
        response.headers.setdefault("Cache-Control", "no-store")
    elif request.url.path.startswith("/assets/"):
        response.headers.setdefault("Cache-Control", "public, max-age=31536000, immutable")
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "same-origin")
    return response


def is_https(request: Request) -> bool:
    # Render and similar hosts end HTTPS at a proxy, so check the forwarded scheme as well
    return request.headers.get("x-forwarded-proto", request.url.scheme) == "https"


def client_address(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for")
    return fwd.split(",")[0].strip() if fwd else (request.client.host if request.client else "unknown")


def current_user(request: Request) -> dict | None:
    return accounts.user_for_session(request.cookies.get(SESSION_COOKIE))


def require_user(user: dict | None = Depends(current_user)) -> dict:
    if user is None:
        raise AccountProblem("login_required", "Log in to use this feature.", None, 401)
    return user


def require_premium(user: dict = Depends(require_user)) -> dict:
    if not user["premium"]:
        raise ValidationProblem("premium_required", "This is a Premium feature.", None, status=403)
    return user


def require_admin(user: dict = Depends(require_user)) -> dict:
    if user["role"] != "admin":
        raise AccountProblem("admin_required", "Only admins can open this page.", None, 403)
    return user


def is_premium(user: dict | None) -> bool:
    return bool(user and user["premium"])


# ------------------------------------------------------------------ open to everyone
@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "model_id": estimator.bundle["model_id"],
        "outlook_model_id": estimator.outlook.bundle["model_id"],
    }


@app.get("/api/meta")
def meta():
    """What the pages need before anyone signs in: model facts for the landing page and the sign-up choices."""
    return estimator.meta() | {
        "premium_price_sgd": settings.PREMIUM_PRICE_SGD,
        "premium_period_days": settings.PREMIUM_PERIOD.days,
        "premium_horizons": settings.PREMIUM_HORIZONS,
        "source_url": settings.SOURCE_URL,
        "codes": {"minutes": CODE_MINUTES, "attempts": CODE_ATTEMPTS},
        "details": {"max_option_pct": MAX_OPTION_PCT, "cap_pct": TOTAL_CAP_PCT},
        "mail_mode": mailer.mode(),
        "towns": towns.towns,
        "town_regions": town_regions(towns.towns),
        "flat_types": towns.flat_types,
        "profile_choices": {
            "age_range": AGE_RANGES,
            "marital_status": MARITAL,
            "gender": GENDERS,
            "household_size": HOUSEHOLD,
            "intent": INTENTS,
            "budget_range": BUDGETS,
            "budget_labels": {c: settings.budget_label(lo, hi) for c, lo, hi in settings.BUDGETS},
            "max_towns": MAX_TOWNS,
        },
    }


# planning regions used to group towns on the sign-up form (URA's five regions)
TOWN_REGIONS = {
    "Central": [
        "BISHAN",
        "BUKIT MERAH",
        "BUKIT TIMAH",
        "CENTRAL AREA",
        "GEYLANG",
        "KALLANG/WHAMPOA",
        "MARINE PARADE",
        "QUEENSTOWN",
        "TOA PAYOH",
    ],
    "East": ["BEDOK", "PASIR RIS", "TAMPINES"],
    "North": ["SEMBAWANG", "WOODLANDS", "YISHUN"],
    "North-East": ["ANG MO KIO", "HOUGANG", "PUNGGOL", "SENGKANG", "SERANGOON"],
    "West": ["BUKIT BATOK", "BUKIT PANJANG", "CHOA CHU KANG", "CLEMENTI", "JURONG EAST", "JURONG WEST", "TENGAH"],
}


def town_regions(known: list[str]) -> dict[str, list[str]]:
    """The towns that have recorded sales, by region. A new town the map does not know yet is still offered."""
    out = {r: [t for t in ts if t in known] for r, ts in TOWN_REGIONS.items()}
    placed = {t for ts in out.values() for t in ts}
    out["Other"] = [t for t in known if t not in placed]
    return {r: ts for r, ts in out.items() if ts}


@app.get("/api/example")
def example():
    """Fixed examples for the landing page and the notes, the only model output visitors see: baseline and slowdown
    predictions for one flat, one block near a new MRT station, and the national outlook. Nothing is stored, and
    visitors cannot choose the address."""
    global _example
    if _example is None:
        req = PredictionRequest(**settings.EXAMPLE_FLAT, scenario="slowdown")
        _example = estimator.predict(req, ["baseline", "slowdown"], True)
        _example["lease_curve"] = estimator.lease_curve(req)
        _example["example_block"] = estimator.block(settings.EXAMPLE_BLOCK)
        _example["outlook"] = estimator.outlook_series(estimator.outlook.baseline)
    return _example | {"details_example": details_example(_example)}


def details_example(base: dict) -> dict | None:
    """The example flat with three extra details picked from the live categories, so it follows what admins offer."""
    year, cats = estimator.today_q.year, categories.all()
    renovation = next((c for c in cats if c["input_type"] == "choice" and c["life_years"]), None)
    counted = next((c for c in cats if c["input_type"] == "count"), None)
    drawback = next(
        ((c, o) for c in cats if c["input_type"] in ("choice", "yesno") for o in c["options"] if o["effect_pct"] < 0),
        None,
    )
    picks = []
    if renovation:
        picks.append((renovation, renovation["options"][0], {"year_done": year - 2}))
    if counted:
        extra = {"quantity": min(3, counted["max_count"])} | ({"year_done": year - 2} if counted["life_years"] else {})
        picks.append((counted, counted["options"][0], extra))
    if drawback:
        picks.append((drawback[0], drawback[1], {}))
    if not picks:
        return None
    choices = [{"category_id": c["category_id"], "option_ids": [o["option_id"]], **x} for c, o, x in picks]
    snap = copy.deepcopy(base)
    detail_rules.apply(snap, categories.resolve(choices, None, year), year)
    return snap["details"] | {"estimated_price": snap["estimated_price"]}


# ------------------------------------------------------------------ creating an account and signing in
def start_session(request: Request, response: Response, user: dict, remember: bool) -> dict:
    token, life = accounts.start_session(user["user_id"], remember)
    response.set_cookie(
        SESSION_COOKIE,
        token,
        httponly=True,
        secure=is_https(request),
        samesite="lax",
        max_age=int(life.total_seconds()) if remember else None,
    )
    return {"user": user}


@app.post("/api/auth/signup/start", status_code=202)
def signup_start(body: EmailOnly, request: Request, response: Response):
    """Step 1: email a 6-digit code. The answer is the same whether or not the address has an account."""
    if mailer.mode() == "demo":
        browser = request.cookies.get(BROWSER_COOKIE) or secrets.token_urlsafe(24)
        response.set_cookie(
            BROWSER_COOKIE, browser, httponly=True, secure=is_https(request), samesite="lax", max_age=30 * 86400
        )
        if not accounts.exists(body.email):
            mailer.demo_claim(body.email, browser)
    return accounts.signup_start(body.email, client_address(request))


@app.post("/api/auth/signup/verify")
def signup_verify(body: SignupVerify):
    """Step 2: a correct code returns a sign-up ticket."""
    return accounts.signup_verify(body.email, body.code)


@app.post("/api/auth/signup/complete", status_code=201)
def signup_complete(body: SignupComplete, request: Request, response: Response):
    """Step 3: password and profile; the account is created and signed in."""
    profile = AccountStore.check_profile(body.profile.model_dump(), set(towns.towns), set(towns.flat_types))
    user = accounts.signup_complete(body.signup_ticket, body.name, body.password, profile)
    return start_session(request, response, user, body.remember)


@app.get("/api/demo/inbox")
def demo_inbox(request: Request, email: str = Query(min_length=3, max_length=254)):
    """Demonstration mode only (no email provider configured): the messages that would have been sent, shown only to
    the browser that signed up with the address."""
    if mailer.mode() != "demo":
        raise HTTPException(status_code=404, detail="Not found.")
    return mailer.demo_outbox(email, request.cookies.get(BROWSER_COOKIE))


@app.post("/api/auth/login")
def login(body: LoginRequest, request: Request, response: Response):
    user = accounts.login(body.email, body.password, client_address(request))
    return start_session(request, response, user, body.remember)


@app.post("/api/auth/logout")
def logout(request: Request, response: Response):
    accounts.end_session(request.cookies.get(SESSION_COOKIE))
    response.delete_cookie(SESSION_COOKIE, samesite="lax", secure=is_https(request), httponly=True)
    return {"user": None}


@app.get("/api/auth/me")
def me(user: dict | None = Depends(current_user)):
    return {"user": user}


@app.post("/api/auth/password/forgot", status_code=202)
def forgot_password(body: EmailOnly, request: Request):
    return accounts.forgot_password(body.email, client_address(request))


@app.post("/api/auth/password/reset")
def reset_password(body: ResetPassword):
    accounts.reset_password(body.email, body.code, body.new_password)
    return {"ok": True}


# ------------------------------------------------------------------ the account
@app.post("/api/account/password")
def change_password(body: PasswordChange, request: Request, user: dict = Depends(require_user)):
    accounts.change_password(
        user["user_id"], body.current_password, body.new_password, request.cookies.get(SESSION_COOKIE)
    )
    return {"ok": True}


@app.put("/api/account/profile")
def update_profile(body: ProfileUpdate, user: dict = Depends(require_user)):
    profile = AccountStore.check_profile(body.profile.model_dump(), set(towns.towns), set(towns.flat_types))
    return {"user": accounts.update_profile(user["user_id"], body.name, profile)}


@app.post("/api/account/delete")
def delete_account(body: DeleteAccount, request: Request, response: Response, user: dict = Depends(require_user)):
    accounts.delete_account(user["user_id"], body.password)
    response.delete_cookie(SESSION_COOKIE, samesite="lax", secure=is_https(request), httponly=True)
    return {"user": None}


@app.get("/api/dashboard")
def get_dashboard(user: dict = Depends(require_user)):
    premium = is_premium(user)
    horizons = settings.HORIZONS if premium else settings.FREE_HORIZONS
    base = estimator.outlook.baseline
    market = {
        "label": estimator.meta()["today"]["label"],
        "horizons": [{"years": h, "pct": round(estimator.outlook.change(base, h)["pct"], 1)} for h in horizons],
        "locked": [] if premium else [5, 10],
    }
    saved = store.list_saved(user["user_id"])
    built = dashboard.build(user, saved, market, premium, store.count_for(user["user_id"]))
    return built | {"properties": properties.list(user["user_id"])}


# ------------------------------------------------------------------ for signed-in users: addresses and outlook
@app.get("/api/addresses")
def addresses(
    q: str = Query(min_length=1, max_length=80), limit: int = Query(8, ge=1, le=20), _: dict = Depends(require_user)
):
    """Search by block and street, or by postal code (full or partial)."""
    return estimator.search(q, limit)


@app.get("/api/blocks/{address}")
def block(address: str, _: dict = Depends(require_user)):
    """What exists at an address: flat types, floor-area ranges, flat models, storey ranges and lease."""
    return estimator.block(address)


@app.get("/api/categories")
def detail_categories(_: dict = Depends(require_user)):
    """The extra property details users can add, grouped, with each option's adjustment."""
    return {"categories": categories.all(), "cap_pct": detail_rules.TOTAL_CAP_PCT, "this_year": this_year()}


@app.get("/api/scenarios")
def scenarios(user: dict = Depends(require_user)):
    premium = is_premium(user)
    return [s | {"locked": not (premium or s["is_baseline"])} for s in estimator.outlook.list()]


@app.get("/api/outlook")
def outlook(scenario: str = "baseline", user: dict = Depends(require_user)):
    """National HDB price index: history and the forecast under a scenario (Premium for non-baseline scenarios)."""
    check_scenario(scenario, is_premium(user))
    return estimator.outlook_series(scenario)


def check_scenario(code: str, premium: bool) -> None:
    if code not in estimator.outlook.scenarios:
        raise ValidationProblem("unknown_scenario", "Choose one of the published scenarios.", "scenario")
    if code != estimator.outlook.baseline and not premium:
        raise ValidationProblem(
            "premium_required",
            "Economic scenarios other than the baseline are a Premium feature.",
            "scenario",
            status=403,
        )


def this_year() -> int:
    return datetime.now(SGT).year


# ------------------------------------------------------------------ predictions
def compute(req: PredictionRequest, scen: list[str], premium: bool) -> tuple[dict, list[dict]]:
    """The model's prediction with the user's extra details applied (not stored)."""
    result = estimator.predict(req, scen, premium)
    items = categories.resolve(
        [d.model_dump() for d in req.details], result["inputs_used"]["lease_commence_year"], this_year()
    )
    detail_rules.apply(result, items, this_year())
    return result, items


def predict_and_store(req: PredictionRequest, user: dict) -> dict:
    premium = is_premium(user)
    check_scenario(req.scenario, premium)
    scen = [estimator.outlook.baseline] + ([req.scenario] if req.scenario != estimator.outlook.baseline else [])
    result, items = compute(req, scen, premium)
    result["prediction_id"] = store.new_id()
    store.save(result, req.model_dump(), user["user_id"])
    categories.record(result["prediction_id"], items)
    return result


@app.post("/api/predictions")
def create_prediction(req: PredictionRequest, user: dict = Depends(require_user)):
    return predict_and_store(req, user) | {"saved_at": None, "label": None, "property_id": None}


def load_prediction(prediction_id: str, user: dict) -> dict | None:
    """Load a stored estimate. For a Premium user, one made on the Free plan gains the Premium parts, saved for
    good, as long as nothing it showed would change. Otherwise it is marked so the page can offer to predict again."""
    snap = store.get(prediction_id, user["user_id"])
    if snap is None or not is_premium(user) or snap.get("access", {}).get("plan") != "free":
        return snap
    try:
        req = PredictionRequest(**snap["request"])
        new, _ = compute(req, [f["scenario"] for f in snap["future"]], True)
        up = estimator.premium_version(snap, new)
    except (ValidationProblem, DetailProblem):  # the flat or a detail can no longer be predicted as before
        up = None
    if up is None:
        snap["access"]["premium_needs_new_prediction"] = True
        return snap
    store.upgrade_snapshot(prediction_id, up)
    return up


@app.get("/api/predictions/{prediction_id}")
def get_prediction(prediction_id: str, user: dict = Depends(require_user)):
    snap = load_prediction(prediction_id, user)
    if snap is None:  # same answer whether it does not exist or belongs to someone else
        raise HTTPException(status_code=404, detail="Prediction not found.")
    return snap | {"property_id": properties.of_prediction(prediction_id)}


@app.get("/api/predictions/{prediction_id}/report.pdf")
def report(prediction_id: str, user: dict = Depends(require_premium)):
    snap = load_prediction(prediction_id, user)
    if snap is None:
        raise HTTPException(status_code=404, detail="Prediction not found.")
    pdf = build_report(snap, user["name"])
    name = "property-insights-" + snap["inputs_used"]["address"].lower().replace(" ", "-")[:60] + ".pdf"
    return Response(
        pdf, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{name}"'}
    )


# ------------------------------------------------------------------ subscription (simulated payment)
@app.post("/api/subscription")
def subscribe(body: SubscribeRequest, user: dict = Depends(require_user)):
    """Simulated payment: no card details are taken and nothing is charged. Retries reuse request_key."""
    return {"user": accounts.pay(user["user_id"], str(body.request_key), body.scenario)}


@app.post("/api/subscription/cancel")
def cancel_subscription(user: dict = Depends(require_user)):
    return {"user": accounts.cancel(user["user_id"])}


@app.post("/api/subscription/resume")
def resume_subscription(user: dict = Depends(require_user)):
    """Take back a cancellation before the period ends. Nothing is paid for the month already covered."""
    return {"user": accounts.resume(user["user_id"])}


@app.get("/api/subscription/payments")
def payment_history(user: dict = Depends(require_user)):
    return accounts.payments(user["user_id"])


# ------------------------------------------------------------------ saved predictions
@app.post("/api/saved", status_code=201)
def save_prediction(body: SaveRequest, user: dict = Depends(require_user)):
    """Bookmark an estimate the user owns (SAVED_PREDICTION)."""
    label = " ".join(body.label.split()) if body.label else None
    return store.bookmark(body.prediction_id, user["user_id"], label or None)


@app.get("/api/saved")
def list_saved(user: dict = Depends(require_user)):
    return store.list_saved(user["user_id"])


@app.patch("/api/saved/{prediction_id}")
def relabel_saved(prediction_id: str, body: LabelUpdate, user: dict = Depends(require_user)):
    label = " ".join(body.label.split()) if body.label else None
    if not store.relabel(prediction_id, user["user_id"], label or None):
        raise HTTPException(status_code=404, detail="Saved prediction not found.")
    return {"prediction_id": prediction_id, "label": label or None}


@app.delete("/api/saved/{prediction_id}", status_code=204)
def delete_saved(prediction_id: str, user: dict = Depends(require_user)):
    """Removes only the bookmark; the estimate itself is kept, unchanged."""
    if not store.unbookmark(prediction_id, user["user_id"]):
        raise HTTPException(status_code=404, detail="Saved prediction not found.")
    return Response(status_code=204)


# ------------------------------------------------------------------ my properties
def property_page(property_id: str, user: dict) -> dict:
    p = properties.get(property_id, user["user_id"])
    hist = properties.history(property_id, user["user_id"])
    latest = load_prediction(hist[0]["prediction_id"], user) if hist else None
    profile = user.get("profile") or {}
    return p | {
        "history": hist,
        "latest": latest,
        "offer": offer_check(p["asking_price"], latest, profile.get("budget_range"))
        if latest and p["asking_price"] and p["purpose"] == "considering"
        else None,
    }


@app.get("/api/properties")
def list_properties(user: dict = Depends(require_user)):
    return properties.list(user["user_id"])


@app.post("/api/properties", status_code=201)
def add_property(body: PropertyCreate, user: dict = Depends(require_user)):
    name = " ".join(body.name.split()) if body.name else None
    pid = properties.create(user["user_id"], body.prediction_id, body.purpose, name, body.asking_price)
    return property_page(pid, user)


@app.get("/api/properties/{property_id}")
def get_property(property_id: str, user: dict = Depends(require_user)):
    return property_page(property_id, user)


@app.patch("/api/properties/{property_id}")
def update_property(property_id: str, body: PropertyUpdate, user: dict = Depends(require_user)):
    """Rename, switch between owned and considering, or set the asking price (null clears it)."""
    changes = body.model_dump(exclude_unset=True)
    if "name" in changes:
        changes["name"] = " ".join((changes["name"] or "").split())
    if any(k in changes and not changes[k] for k in ("name", "purpose")):
        raise ValidationProblem("invalid_name", "Enter a name.", "name")
    properties.update(property_id, user["user_id"], changes)
    return property_page(property_id, user)


@app.post("/api/properties/{property_id}/predict")
def predict_property(property_id: str, body: PropertyPredict, user: dict = Depends(require_user)):
    """A fresh prediction for a kept flat, with its stored or edited details. Earlier results stay as they are."""
    p = properties.get(property_id, user["user_id"])
    given = body.inputs.model_dump() if body.inputs else p["inputs"]
    req = PredictionRequest(**(given | {"address": p["inputs"]["address"], "scenario": estimator.outlook.baseline}))
    result = predict_and_store(req, user)
    properties.add_result(property_id, user["user_id"], result["prediction_id"], req.model_dump(exclude={"scenario"}))
    return property_page(property_id, user)


@app.delete("/api/properties/{property_id}", status_code=204)
def remove_property(property_id: str, user: dict = Depends(require_user)):
    """Takes the flat off the list. Its predictions stay in the account."""
    properties.remove(property_id, user["user_id"])
    return Response(status_code=204)


# ------------------------------------------------------------------ comparison (Premium)
@app.get("/api/towns")
def town_options():
    return towns.options()


@app.get("/api/compare/towns")
def compare_towns(
    town: list[str] = Query(min_length=2, max_length=3),
    flat_type: str | None = Query(default=None, max_length=20),
    _: dict = Depends(require_premium),
):
    if flat_type and flat_type not in towns.flat_types:
        raise ValidationProblem("invalid_flat_type", "Choose a flat type from the list.", "flat_type")
    out = [towns.town(t, flat_type or None) for t in town]
    if any(o is None for o in out):
        raise ValidationProblem("unknown_town", "Choose towns from the list.", "town")
    return out


@app.get("/api/compare/saved")
def compare_saved(id: list[str] = Query(min_length=2, max_length=3), user: dict = Depends(require_premium)):
    out = []
    for pid in id:
        snap = load_prediction(pid, user)
        kept = properties.of_prediction(pid)
        if snap is None or not (snap.get("saved_at") or kept):
            raise HTTPException(status_code=404, detail="Saved prediction not found.")
        name = properties.get(kept, user["user_id"])["name"] if kept else None
        out.append(summary(snap, pid, snap["saved_at"], snap["label"] or name))
    return out


@app.get("/api/compare/flats")
def comparable_flats(user: dict = Depends(require_user)):
    """What can be compared: the latest result of each property, then saved predictions of other flats."""
    mine = [p["latest"] | {"label": p["name"]} for p in properties.list(user["user_id"]) if p["latest"]]
    ids = {x["prediction_id"] for x in mine}
    return mine + [s for s in store.list_saved(user["user_id"]) if s["prediction_id"] not in ids]


# ------------------------------------------------------------------ admin
def live_models() -> dict:
    b, o = estimator.bundle, estimator.outlook.bundle
    m = b["metrics"]
    return {
        "valuation": {
            "model_id": b["model_id"],
            "trained_at": b["trained_at"],
            "data": f"{b['data_period']['start']} to {b['data_period']['end']}",
            "sales": b["data_period"]["sales"],
            "mape_pct": round(m["mape"] * 100, 2),
            "within_10pct": round(m["within_10pct"] * 100, 1),
            "test_period": m["test_period"],
        },
        "market_outlook": {
            "model_id": o["model_id"],
            "trained_at": o["trained_at"],
            "data": o["trained_on"],
            "backtest_1y_pct": o["backtest"]["1"]["mean_abs_error_pct"],
            "backtest_5y_pct": o["backtest"]["5"]["mean_abs_error_pct"],
        },
        "market_level": estimator.meta()["today"]["label"],
    }


@app.get("/api/admin/overview")
def admin_overview(_: dict = Depends(require_admin)):
    tx = towns.tx
    runs = updater.runs(1)
    return {
        "accounts": accounts.counts(),
        "analytics": accounts.analytics(),
        "predictions": store.counts(),
        "data": {
            "transactions": int(len(tx)),
            "period": f"{tx.month.min():%b %Y} – {tx.month.max():%b %Y}",
            "towns": len(towns.towns),
            "blocks": int(len(estimator.blocks)),
        },
        "models": live_models(),
        "updates": schedule.info() | {"last_run": runs[0] if runs else None},
        "categories": len(categories.all()),
        "audit": accounts.audit_log(),
    }


@app.get("/api/admin/users")
def admin_users(_: dict = Depends(require_admin)):
    saved = store.saved_counts()
    return [u | {"saved": saved.get(u["user_id"], 0)} for u in accounts.list_users()]


@app.patch("/api/admin/users/{user_id}")
def admin_update_user(user_id: str, body: AdminUserUpdate, admin: dict = Depends(require_admin)):
    changes = body.model_dump(exclude_none=True)
    if not changes:
        raise AccountProblem("nothing_to_change", "Choose a change to make.", None, 422)
    return accounts.admin_update(admin, user_id, changes)


def user_page(user_id: str) -> dict:
    return accounts.admin_view(user_id) | {
        "saved": store.saved_counts().get(user_id, 0),
        "flats_checked": store.count_for(user_id),
        "predictions": store.recent(user_id),
    }


@app.get("/api/admin/users/{user_id}")
def admin_user(user_id: str, _: dict = Depends(require_admin)):
    return user_page(user_id)


@app.put("/api/admin/users/{user_id}")
def admin_edit_user(user_id: str, body: AdminUserEdit, admin: dict = Depends(require_admin)):
    profile = body.profile and AccountStore.check_profile(
        body.profile.model_dump(), set(towns.towns), set(towns.flat_types)
    )
    accounts.admin_edit(admin, user_id, body.name, body.email, profile)
    return user_page(user_id)


@app.post("/api/admin/users/{user_id}/password-reset")
def admin_password_reset(user_id: str, admin: dict = Depends(require_admin)):
    accounts.admin_send_reset(admin, user_id)
    return user_page(user_id)


@app.post("/api/admin/users/{user_id}/sign-out")
def admin_sign_out(user_id: str, admin: dict = Depends(require_admin)):
    accounts.admin_sign_out(admin, user_id)
    return user_page(user_id)


@app.post("/api/admin/users/{user_id}/delete")
def admin_delete_user(user_id: str, body: AdminUserDelete, admin: dict = Depends(require_admin)):
    accounts.admin_delete(admin, user_id, body.confirm_email)
    return {"ok": True}


@app.get("/api/admin/categories")
def admin_categories(_: dict = Depends(require_admin)):
    usage = categories.usage()
    return {
        "categories": [c | {"used": usage.get(c["category_id"], 0)} for c in categories.all(include_retired=True)],
        "groups": detail_rules.GROUPS,
        "limits": {
            "option_pct": detail_rules.MAX_OPTION_PCT,
            "total_pct": detail_rules.TOTAL_CAP_PCT,
            "max_count": detail_rules.MAX_COUNT,
        },
    }


@app.post("/api/admin/categories", status_code=201)
def admin_create_category(body: CategoryIn, admin: dict = Depends(require_admin)):
    c = categories.create(body.model_dump(), admin["email"])
    accounts.audit(admin, "add_category", c["name"], f"{c['input_type']}, {len(c['options'])} options")
    return c


@app.put("/api/admin/categories/{category_id}")
def admin_update_category(category_id: str, body: CategoryIn, admin: dict = Depends(require_admin)):
    c = categories.update(category_id, body.model_dump())
    opts = ", ".join(f"{o['label']} {o['effect_pct']:+g}%" for o in c["options"] if o["status"] == "active")
    accounts.audit(admin, "edit_category", c["name"], opts[:300])
    return c


@app.patch("/api/admin/categories/{category_id}")
def admin_category_status(category_id: str, body: CategoryStatus, admin: dict = Depends(require_admin)):
    c = categories.set_status(category_id, body.status)
    accounts.audit(admin, "retire_category" if body.status == "retired" else "restore_category", c["name"], None)
    return c


@app.get("/api/admin/updates")
def admin_updates(_: dict = Depends(require_admin)):
    """The automatic data updates: schedule, recent runs and the live models. Read-only."""
    return {"schedule": schedule.info(), "runs": updater.runs(), "live": live_models()}


# ------------------------------------------------------------------ the web app
# serve the built React app (npm run build) from the same server
if (FRONTEND / "index.html").exists():
    app.mount("/assets", StaticFiles(directory=FRONTEND / "assets"), name="assets")
    if (FRONTEND / "fonts").exists():
        app.mount("/fonts", StaticFiles(directory=FRONTEND / "fonts"), name="fonts")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        if path.startswith("api/"):  # unknown API paths stay JSON 404s instead of returning the web page
            raise HTTPException(status_code=404, detail="Not found.")
        f = (FRONTEND / path).resolve()
        inside = f.is_relative_to(FRONTEND.resolve())
        page = f if path and inside and f.is_file() else FRONTEND / "index.html"
        # The page itself is checked for a newer version on every visit; the hashed files it loads never change
        return FileResponse(page, headers={"Cache-Control": "no-cache"})
else:

    @app.get("/", include_in_schema=False)
    def frontend_missing():
        # Without this the home page is a bare 404, which looks like the whole service is broken.
        return JSONResponse(
            status_code=503,
            content={
                "code": "frontend_not_built",
                "message": "The API is running, but frontend/dist is missing. Commit frontend/dist or build it with "
                "'cd frontend && npm ci && npm run build'. API docs are at /docs.",
            },
        )
