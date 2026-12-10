"""FastAPI application: current and future price prediction prototype (HDB resale flats).

Run:  uvicorn app.main:app --reload        (from the backend folder)
Docs: http://localhost:8000/docs

Accounts and payments are not part of this prototype. To demonstrate the free and Premium split, the
interface sends the header  X-Demo-Plan: premium  when the user switches the demo plan. The server, not
the interface, decides what each plan receives (NFR-13); in the full system the plan comes from the
verified account's subscription instead of a header.
"""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, Header, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .estimator import Estimator, ValidationProblem
from .schemas import PredictionRequest
from .store import PredictionStore

ROOT = Path(__file__).resolve().parents[1]
FRONTEND = ROOT.parent / "frontend" / "dist"
GUEST_COOKIE = "guest_token"

app = FastAPI(title="Real Estate Price Prediction – Prototype API", version="0.2.0")
estimator = Estimator()
store = PredictionStore(ROOT / "data" / "app.sqlite3")


def is_premium(plan: str | None) -> bool:
    return (plan or "").strip().lower() == "premium"


@app.exception_handler(ValidationProblem)
async def _invalid(_: Request, exc: ValidationProblem):
    return JSONResponse(
        status_code=exc.status,
        content={"code": exc.code, "message": exc.message, "field": exc.field, "suggestions": exc.suggestions},
    )


@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "model_id": estimator.bundle["model_id"],
        "outlook_model_id": estimator.outlook.bundle["model_id"],
    }


@app.get("/api/meta")
def meta():
    return estimator.meta()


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
def scenarios(x_demo_plan: str | None = Header(default=None)):
    premium = is_premium(x_demo_plan)
    return [s | {"locked": not (premium or s["is_baseline"])} for s in estimator.outlook.list()]


@app.get("/api/outlook")
def outlook(scenario: str = "baseline", x_demo_plan: str | None = Header(default=None)):
    """National HDB price index: history and the forecast under a scenario (Premium for non-baseline scenarios)."""
    check_scenario(scenario, is_premium(x_demo_plan))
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


@app.post("/api/predictions")
def create_prediction(
    req: PredictionRequest, request: Request, response: Response, x_demo_plan: str | None = Header(default=None)
):
    premium = is_premium(x_demo_plan)
    check_scenario(req.scenario, premium)
    scen = [estimator.outlook.baseline] + ([req.scenario] if req.scenario != estimator.outlook.baseline else [])
    result = estimator.predict(req, scen, premium)
    token = request.cookies.get(GUEST_COOKIE) or store.new_token()
    result["prediction_id"] = store.new_id()
    store.save(token, result, req.model_dump())
    # Render and similar hosts end HTTPS at a proxy, so check the forwarded scheme as well
    https = request.headers.get("x-forwarded-proto", request.url.scheme) == "https"
    response.set_cookie(GUEST_COOKIE, token, httponly=True, secure=https, samesite="lax", max_age=7 * 24 * 3600)
    return result


@app.get("/api/predictions/{prediction_id}")
def get_prediction(prediction_id: str, request: Request):
    snap = store.get(prediction_id, request.cookies.get(GUEST_COOKIE))
    if snap is None:  # same answer whether it does not exist or belongs to someone else
        raise HTTPException(status_code=404, detail="Prediction not found.")
    return snap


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
