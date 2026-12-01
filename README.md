# Property Insights – Future Price Prediction Prototype

Prototype for FYP **CSIT-26-S1-16, Interactive Website for Real Estate Price Prediction in Singapore**.
A user enters an HDB flat's address or postal code. The form then only offers what exists in that block, and the
site returns today's estimated price plus predictions for 1, 3, 5 and 10 years ahead, driven by Singapore's GDP
growth, interest rates, inflation, population, new housing supply and property cooling measures.

## What is implemented

| Requirement Specification | In the prototype |
|---|---|
| Current price estimate | LightGBM valuation with a 90% range (MAPIE conformal) and SHAP factor explanation, adjusted to today's market level with the HDB Resale Price Index |
| Future price prediction | 1, 3 and 5 years (Free) and 10 years (Premium), each with a 90% range |
| Economic scenarios | Baseline for everyone; Premium compares Higher interest rates, Economic slowdown, Stronger growth, Tighter cooling measures and More housing supply |
| Prediction breakdown | Free: market growth vs lease ageing. Premium: the market part split by driver |
| Dynamic form | Address or 6-digit postal code lookup. Flat types not in the block are turned off, storey ranges stop at the block's highest recorded floor, floor area is limited to the block's range for that flat type (±10%), and flat models come from the block |
| Validation | Repeated on the server: `flat_type_not_in_block`, `storey_above_block`, `floor_area_out_of_range`, `invalid_flat_model`, `premium_required` |
| Future outlook screen | Property timeline baseline vs scenario, factor breakdown, national HDB Resale Price Index history and forecast |
| Prediction snapshots | Each prediction and its future rows (`future_prediction` table) are stored per anonymous guest session |

**Free and Premium in the demo:** there are no accounts in the prototype. The "Demo plan" switch in the
navigation sends an `X-Demo-Plan: premium` header, and the server enforces the split (HTTP 403
`premium_required` for locked scenarios). In the full system this comes from the user's subscription.

## How a future price is calculated

```
today's price   = valuation model estimate × RPI(today) / RPI(model's market month)
aged value      = valuation model re-run with the lease h years shorter, at today's market level
future price    = aged value × (1 + predicted market change over h years under the scenario)
90% range       = combines the valuation range with the outlook model's back-tested error at that horizon
```

**Market outlook model** (`backend/app/outlook.py`, trained by `pipeline/train_outlook.py`): an error-correction
regression on quarterly data from 1995. Next quarter's index growth depends on recent growth, how far prices sit
from their long-run link with incomes, and last quarter's GDP growth, inflation, population growth and interest
rate. Coefficient signs are constrained to economic sense. The effects of cooling measures (−0.35% a quarter while
one is new) and housing supply are set by assumption because the data is too short to estimate them reliably.
Each driver's contribution is the change in the prediction when that driver is held neutral.

### Honest back-test

Each quarter from 2005 the model was refitted on earlier data and run forward with the economic conditions that
actually followed:

| Horizon | Model mean absolute error | "No change" guess |
|---|---|---|
| 1 year | 6.3% | 5.6% |
| 3 years | 21.4% | 17.2% |
| 5 years | 32.3% | 27.2% |
| 10 years | 58.0% | 29.0% |

The model does not beat a "no change" forecast, so the ranges are wide (about ±50% at 5 years) and the app says so.
The value of the prediction is in showing **how** the economy moves the price under each scenario, not a precise
number. The Requirement Specification's illustrative accuracy figures should be updated to these.

**Today's estimate** (valuation model, tested on 17,905 unseen sales from Jul 2023 – Mar 2024): 3.9% mean
absolute percentage error (baseline 11.3%), 94.7% within 10%, R² 0.967, 90% range held 87.6% of the time.

## Run it

Requires Python 3.11+ and Node.js 18+.

```bash
cd backend
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python pipeline/prepare_data.py
python pipeline/train.py
python pipeline/train_outlook.py
pytest -q                                               # 11 API tests
uvicorn app.main:app --port 8000                        # open http://localhost:8000 (API docs: /docs)

# Frontend development with hot reload (keep uvicorn running)
cd ../frontend && npm install && npm run dev            # open http://localhost:5173
npm run build                                           # rebuilds frontend/dist
```

Try `520275` (275 Tampines St 22: 3-room and 4-room only, 12 storeys) or `822270` (270B Punggol Field, 18 storeys).

## Deploy to Render

`render.yaml` is a Render Blueprint. In the Render dashboard choose **New → Blueprint**, pick the GitHub repository
and click **Apply**. Keep `frontend/dist` in the repository.

| Setting | Value |
|---|---|
| Build | `cd backend && pip install -r requirements.txt && python pipeline/prepare_data.py && python pipeline/train.py && python pipeline/train_outlook.py` |
| Start | `cd backend && uvicorn app.main:app --host 0.0.0.0 --port $PORT` |
| Health check | `/api/health` |
| Plan | `free` (512 MB; the running app uses about 270 MB) |

The free service sleeps after 15 idle minutes and SQLite snapshots are cleared on each redeploy or restart.

## API

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/meta` | Property and flat types, horizons, today's market level, model information |
| GET | `/api/addresses?q=` | Suggestions by address or postal code prefix |
| GET | `/api/blocks/{address or postal code}` | Block details that drive the form: flat types with area ranges and models, storey ranges, lease, postal code |
| GET | `/api/scenarios` | Economic scenarios and their assumptions, with `locked` for Free |
| GET | `/api/outlook?scenario=` | HDB Resale Price Index history and forecast with its 90% band |
| POST | `/api/predictions` | Today's price and future prices. Body: `property_type`, `address`, `flat_type`, `floor_area_sqm`, `storey_range`, optional `flat_model`, `scenario` |
| GET | `/api/predictions/{id}` | Read back a prediction (only for the guest session that made it) |
| GET | `/api/health` | Active model IDs |

Validation problems return `{code, message, field, suggestions}` so the form can point at the field.

## Differences from the full design

| Full design | Prototype | Why |
|---|---|---|
| HDB, condominium and landed | HDB only | URA private transaction data is not included |
| OneMap search | Offline list of 9,576 HDB blocks with postal codes | No API key or network needed |
| Accounts and subscriptions | Demo plan switch, enforced by the server | Accounts are out of scope |
| PostgreSQL | SQLite with the same tables | Runs with no database server |
| Highest floor from HDB property data | Highest floor recorded in resales since 2017 | Same data source as the model; a block's top floors may never have been sold |

## Data sources

- HDB resale prices 2017 – Mar 2024 (data.gov.sg, via a public copy in `javianng/housing-pricing-forecasting`)
- HDB Resale Price Index 1990Q1 – 2026Q3 (hdb.gov.sg)
- 1-year Treasury bill yield (SingStat table M700071, source MAS)
- Real GDP per person, CPI inflation, population (World Bank WDI via FRED and github.com/datasets)
- HDB flats completed (data.gov.sg; HDB Key Statistics for recent years; 2018, 2021 and 2022 interpolated)
- Property cooling measures 2010 – 2024 (compiled by the project team from MAS, MND and HDB announcements)
- Block postal codes (OneMap-derived building list in `xkjyeah/singapore-postal-codes`)
- Scenario values: the project team's illustrative assumptions (`backend/data/raw/economic/scenarios.json`)

## Project layout

```
backend/
  app/        main.py (routes), estimator.py (valuation, block limits, future prices), outlook.py (market model),
              features.py, store.py, schemas.py
  pipeline/   prepare_data.py, train.py, train_outlook.py
  data/raw/   transaction, location, economic and postal code data
  tests/      API tests
frontend/     React + Tailwind (Vite); src/components: PredictForm, AddressInput, ResultView, OutlookPage, ui
```

Predictions are indicative only and are not a formal valuation.
