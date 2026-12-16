"""FastAPI application: current and future price prediction prototype (HDB resale flats).

Run:  uvicorn app.main:app --reload        (from the backend folder)
Docs: http://localhost:8000/docs

Accounts
- Public users can predict without an account (free features).
- Registered users can save predictions. Premium users (simulated payment, SUBSCRIPTION and SIM_PAYMENT) also
  get the 10-year prediction, economic scenarios, the factor breakdown, comparisons and the PDF report.
- Estimates made while signed in belong to the account; guest estimates are claimed at sign-in (Section 9.2.1).
- Admins manage accounts and model versions on the admin page, and can use every Premium feature.
The server decides what each user receives from the signed-in account (NFR-13); the interface only
reflects it. The first admin is created from the ADMIN_EMAIL and ADMIN_PASSWORD environment variables.
"""

from __future__ import annotations

import json
import os
import threading
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .accounts import PREMIUM_PRICE_SGD, AccountProblem, AccountStore
from .estimator import Estimator, ValidationProblem
from .insights import TownStats
from .report import build_report
from .schemas import (
    ActivateModel,
    AdminUserUpdate,
    LabelUpdate,
    LoginRequest,
    PasswordChange,
    PredictionRequest,
    RegisterRequest,
    SaveRequest,
    SubscribeRequest,
)
from .store import PredictionStore, SaveProblem, open_db, summary

ROOT = Path(__file__).resolve().parents[1]
ARTIFACTS = ROOT / "artifacts"
PROCESSED = ROOT / "data" / "processed"
FRONTEND = ROOT.parent / "frontend" / "dist"
GUEST_COOKIE = "guest_token"
SESSION_COOKIE = "pi_session"

app = FastAPI(title="Real Estate Price Prediction – Prototype API", version="0.3.0")
estimator = Estimator()
towns = TownStats(PROCESSED, estimator.index_factor, estimator.meta()["today"]["label"])
_conn, _lock = open_db(Path(os.environ.get("APP_DB", ROOT / "data" / "app.sqlite3")))
accounts = AccountStore(_conn, _lock)  # first: the prediction tables reference app_user
store = PredictionStore(_conn, _lock)
_model_lock = threading.Lock()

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
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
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


# ------------------------------------------------------------------ public data
@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "model_id": estimator.bundle["model_id"],
        "outlook_model_id": estimator.outlook.bundle["model_id"],
    }


@app.get("/api/meta")
def meta():
    return estimator.meta() | {"premium_price_sgd": PREMIUM_PRICE_SGD}


@app.get("/api/addresses")
def addresses(q: str = Query(min_length=1, max_length=80), limit: int = Query(8, ge=1, le=20)):
    """Search by block and street, or by postal code (full or partial)."""
    return estimator.search(q, limit)


@app.get("/api/blocks/{address}")
def block(address: str):
    """What exists at an address: flat types, floor-area ranges, flat models, storey ranges and lease."""
    return estimator.block(address)


EXAMPLE = {
    "property_type": "hdb",
    "address": "520275",
    "flat_type": "4 ROOM",
    "floor_area_sqm": 105,
    "storey_range": "10 TO 12",
}
_example: dict | None = None


@app.get("/api/example")
def example():
    """A fixed example for the home page: baseline and slowdown predictions for one flat. Not stored."""
    global _example
    if _example is None:
        req = PredictionRequest(**EXAMPLE, scenario="slowdown")
        _example = estimator.predict(req, ["baseline", "slowdown"], True)
        _example["lease_curve"] = estimator.lease_curve(req)
    return _example


@app.get("/api/scenarios")
def scenarios(user: dict | None = Depends(current_user)):
    premium = is_premium(user)
    return [s | {"locked": not (premium or s["is_baseline"])} for s in estimator.outlook.list()]


@app.get("/api/outlook")
def outlook(scenario: str = "baseline", user: dict | None = Depends(current_user)):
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


# ------------------------------------------------------------------ predictions
@app.post("/api/predictions")
def create_prediction(
    req: PredictionRequest, request: Request, response: Response, user: dict | None = Depends(current_user)
):
    premium = is_premium(user)
    check_scenario(req.scenario, premium)
    scen = [estimator.outlook.baseline] + ([req.scenario] if req.scenario != estimator.outlook.baseline else [])
    result = estimator.predict(req, scen, premium)
    result["prediction_id"] = store.new_id()
    if user:  # authenticated requests are linked to their owner
        store.save(result, req.model_dump(), user["user_id"], None)
    else:  # anonymous ones to an opaque guest session
        token = request.cookies.get(GUEST_COOKIE) or store.new_token()
        store.save(result, req.model_dump(), None, token)
        response.set_cookie(
            GUEST_COOKIE, token, httponly=True, secure=is_https(request), samesite="lax", max_age=7 * 24 * 3600
        )
    return result | {"saved_at": None, "label": None}


def load_prediction(prediction_id: str, request: Request, user: dict | None) -> dict | None:
    """Load a stored estimate. For a Premium user, one made on the Free plan gains the Premium parts, saved for
    good, as long as nothing it showed would change. Otherwise it is marked so the page can offer to predict again."""
    snap = store.get(prediction_id, request.cookies.get(GUEST_COOKIE), user and user["user_id"])
    if snap is None or not is_premium(user) or snap.get("access", {}).get("plan") != "free":
        return snap
    try:
        up = estimator.premium_version(snap, PredictionRequest(**snap["request"]))
    except ValidationProblem:  # the flat can no longer be predicted, for example after a data update
        up = None
    if up is None:
        snap["access"]["premium_needs_new_prediction"] = True
        return snap
    store.upgrade_snapshot(prediction_id, up)
    return up


@app.get("/api/predictions/{prediction_id}")
def get_prediction(prediction_id: str, request: Request, user: dict | None = Depends(current_user)):
    snap = load_prediction(prediction_id, request, user)
    if snap is None:  # same answer whether it does not exist or belongs to someone else
        raise HTTPException(status_code=404, detail="Prediction not found.")
    return snap


@app.get("/api/predictions/{prediction_id}/report.pdf")
def report(prediction_id: str, request: Request, user: dict = Depends(require_premium)):
    snap = load_prediction(prediction_id, request, user)
    if snap is None:
        raise HTTPException(status_code=404, detail="Prediction not found.")
    pdf = build_report(snap, user["name"])
    name = "property-insights-" + snap["inputs_used"]["address"].lower().replace(" ", "-")[:60] + ".pdf"
    return Response(
        pdf, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{name}"'}
    )


# ------------------------------------------------------------------ accounts
def _login_response(request: Request, response: Response, user: dict, remember: bool) -> dict:
    # claim this browser's guest estimates by presenting the same guest token (Section 9.2.1)
    claimed = store.claim_guest(request.cookies.get(GUEST_COOKIE), user["user_id"])
    token, life = accounts.start_session(user["user_id"], remember)
    response.set_cookie(
        SESSION_COOKIE,
        token,
        httponly=True,
        secure=is_https(request),
        samesite="lax",
        max_age=int(life.total_seconds()) if remember else None,
    )
    return {"user": user, "claimed": claimed}


@app.post("/api/auth/register", status_code=201)
def register(body: RegisterRequest, request: Request, response: Response):
    user = accounts.register(body.email, body.password, body.name)
    return _login_response(request, response, user, remember=False)


@app.post("/api/auth/login")
def login(body: LoginRequest, request: Request, response: Response):
    user = accounts.login(body.email, body.password, client_address(request))
    return _login_response(request, response, user, body.remember)


@app.post("/api/auth/logout")
def logout(request: Request, response: Response):
    accounts.end_session(request.cookies.get(SESSION_COOKIE))
    response.delete_cookie(SESSION_COOKIE, samesite="lax", secure=is_https(request), httponly=True)
    return {"user": None}


@app.get("/api/auth/me")
def me(user: dict | None = Depends(current_user)):
    return {"user": user}


@app.post("/api/account/password")
def change_password(body: PasswordChange, request: Request, user: dict = Depends(require_user)):
    accounts.change_password(
        user["user_id"], body.current_password, body.new_password, request.cookies.get(SESSION_COOKIE)
    )
    return {"ok": True}


@app.post("/api/subscription")
def subscribe(body: SubscribeRequest, user: dict = Depends(require_user)):
    """Simulated payment: no card details are taken and nothing is charged. Retries reuse request_key."""
    return {"user": accounts.pay(user["user_id"], str(body.request_key), body.scenario)}


@app.post("/api/subscription/cancel")
def cancel_subscription(user: dict = Depends(require_user)):
    return {"user": accounts.cancel(user["user_id"])}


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
def compare_saved(
    request: Request, id: list[str] = Query(min_length=2, max_length=3), user: dict = Depends(require_premium)
):
    out = []
    for pid in id:
        snap = load_prediction(pid, request, user)
        if snap is None or not snap.get("saved_at"):
            raise HTTPException(status_code=404, detail="Saved prediction not found.")
        out.append(summary(snap, pid, snap["saved_at"], snap["label"]))
    return out


# ------------------------------------------------------------------ admin
def _model_versions() -> list[dict]:
    active_val = (ARTIFACTS / "ACTIVE").read_text().strip()
    active_out = (ARTIFACTS / "OUTLOOK_ACTIVE").read_text().strip()
    out = []
    for d in sorted(p for p in ARTIFACTS.iterdir() if p.is_dir()):
        if (d / "bundle.json").exists():
            b = json.loads((d / "bundle.json").read_text())
            m = b["metrics"]
            out.append(
                {
                    "model_id": b["model_id"],
                    "task": "valuation",
                    "algorithm": b["algorithm"],
                    "trained_at": b["trained_at"],
                    "data": f"{b['data_period']['start']} to {b['data_period']['end']}",
                    "active": d.name == active_val,
                    "metrics": {
                        "mape_pct": round(m["mape"] * 100, 2),
                        "within_10pct": round(m["within_10pct"] * 100, 1),
                        "interval_coverage_pct": round(m["interval_observed_coverage"] * 100, 1),
                        "test_sales": m["test_sales"],
                    },
                }
            )
        elif (d / "outlook.json").exists():
            b = json.loads((d / "outlook.json").read_text())
            out.append(
                {
                    "model_id": b["model_id"],
                    "task": "market_outlook",
                    "algorithm": b["method"].split(":")[0],
                    "trained_at": b["trained_at"],
                    "data": b["trained_on"],
                    "active": d.name == active_out,
                    "metrics": {f"mae_{k}y_pct": v["mean_abs_error_pct"] for k, v in b["backtest"].items()},
                }
            )
    return sorted(out, key=lambda x: (x["task"], x["trained_at"]), reverse=True)


@app.get("/api/admin/overview")
def admin_overview(_: dict = Depends(require_admin)):
    tx = towns.tx
    return {
        "accounts": accounts.counts(),
        "predictions": store.counts(),
        "data": {
            "transactions": int(len(tx)),
            "period": f"{tx.month.min():%b %Y} – {tx.month.max():%b %Y}",
            "towns": len(towns.towns),
            "blocks": int(len(estimator.blocks)),
            "market_level": estimator.meta()["today"],
        },
        "models": {"valuation": estimator.bundle["model_id"], "market_outlook": estimator.outlook.bundle["model_id"]},
        "scenarios": [
            {"code": s["code"], "name": s["name"], "is_baseline": s["is_baseline"]} for s in estimator.outlook.list()
        ],
        "scenario_version": estimator.outlook.scenario_version,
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


@app.get("/api/admin/models")
def admin_models(_: dict = Depends(require_admin)):
    return _model_versions()


@app.post("/api/admin/models/activate")
def admin_activate(body: ActivateModel, admin: dict = Depends(require_admin)):
    """Publish a trained model version: new predictions use it at once; saved predictions keep theirs."""
    global estimator, towns, _example
    versions = {v["model_id"]: v for v in _model_versions()}
    v = versions.get(body.model_id)
    if v is None:
        raise AccountProblem("not_found", "Model version not found.", "model_id", 404)
    if v["active"]:
        return {"models": _model_versions()}
    pointer = ARTIFACTS / ("ACTIVE" if v["task"] == "valuation" else "OUTLOOK_ACTIVE")
    with _model_lock:
        previous = pointer.read_text()
        pointer.write_text(body.model_id)
        try:
            new = Estimator()  # loads and checks the version before it is used
        except Exception as e:  # noqa: BLE001 - any load failure must leave the old model in place
            pointer.write_text(previous)
            raise AccountProblem(
                "model_load_failed", f"The model could not be loaded, nothing changed ({e}).", None, 500
            ) from e
        estimator = new
        towns = TownStats(PROCESSED, estimator.index_factor, estimator.meta()["today"]["label"])
        _example = None
    accounts.audit(admin, "publish_model", body.model_id, f"{v['task']} (was {previous.strip()})")
    return {"models": _model_versions()}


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
        return FileResponse(f if path and inside and f.is_file() else FRONTEND / "index.html")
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
