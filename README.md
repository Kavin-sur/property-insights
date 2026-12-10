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
| Home page and notes | Introduces the product with a live example flat, the comparison with other portals, data sources and three notes on the method (testing, new MRT stations, remaining lease) |
| Prediction snapshots | Each prediction and its future rows (`future_prediction` table) are stored per anonymous guest session |

**Free and Premium in the demo:** there are no accounts in the prototype. The "Demo plan" switch in the
navigation sends an `X-Demo-Plan: premium` header, and the server enforces the split (HTTP 403
`premium_required` for locked scenarios). In the full system this comes from the user's subscription.

## How a future price is calculated

```
today's price   = valuation model estimate × RPI(today) / RPI(model's market month)
                  (distance to MRT counts every station open today, including those opened since the data ended)
aged value      = valuation model re-run with the lease h years shorter, at today's market level
new MRT         = + 2.1% if an announced station opens by the target date and brings the nearest MRT ≥ 0.3 km closer
future price    = (aged value + new MRT) × (1 + predicted market change over h years under the scenario)
90% range       = combines the valuation range with the outlook model's real-time back-tested error at that horizon
```

**Market outlook model** (`backend/app/outlook.py`, trained by `pipeline/train_outlook.py`): an error-correction
model on quarterly data from 1995.
- **Long-run anchor:** HDB resale prices follow household incomes (nominal GDP per person) in the long run. When prices
  are high relative to incomes, growth slows; when they are low, it picks up.
- **Fitted terms:** income growth, population growth and recent momentum.
- **Assumed terms:** changes in interest rates (−0.25 log points a quarter per percentage point; most HDB buyers can use
  the fixed HDB loan rate), cooling measures (−0.35 per measure in the past year) and HDB supply against its long-run
  average (−0.08 per extra flat per 1,000 residents). The data cannot separate these reliably. Halving or doubling the
  first two barely changes the test results; doubling the supply effect worsens the 10-year error.
- Each driver's contribution is the change in the prediction when that driver is held neutral.

**New MRT stations** (`data/raw/mrt_stations_new.csv`, built by `pipeline/build_mrt_stations.py`): 51 stations opened
since November 2022 or announced, with LTA opening dates: Thomson-East Coast Line 4 and 5, Punggol Coast, Hume,
Circle Line 6, Downtown Line 3 extension, Jurong Region Line, Cross Island Line phases 1 and 2 and the Punggol
extension, and Brickland. When stations opened in 2019–2022, flats whose nearest station came at least 0.3 km closer
rose **2.1%** relative to other flats in their town (95% CI 0.8% to 3.4%, 151 blocks); the valuation model's distance
effect implies more (3.9%), so future stations add the observed 2.1% instead.

### What changed and how much it helped

Each quarter from 2005 the model was refitted on earlier data and forecast **in real time**: incomes and population
grow at their 20-year averages, interest rates and supply stay at their latest values, and no new cooling measures are
assumed. Mean absolute error of the predicted change in the HDB Resale Price Index:

| Horizon | Previous model | New model | Prices keep growing at their average since 1995 | No change |
|---|---|---|---|---|
| 1 year | 6.6% | **4.1%** | 5.6% | 6.5% |
| 3 years | 22.3% | **10.1%** | 17.2% | 20.4% |
| 5 years | 31.2% | **17.6%** | 27.2% | 32.4% |
| 10 years | 29.3% | **25.7%** | 29.0% | 40.5% |

When the economy that actually followed is given to the model (as a scenario does), the errors are 3.9%, 7.6%, 9.5%
and 7.2%, so most of the remaining error comes from not knowing the future economy. The biggest gain came from fixing
the long-run link between prices and incomes: the previous model estimated it from short early data and kept
under-predicting. Two ideas did not help and were left out: resale supply from flats reaching their 5-year minimum
occupation period (it helped after 2013 but badly hurt earlier years), and a fitted interest-rate effect.

Checked separately: for forecasts made from 2013 onwards, the new model beats the average-growth forecast at 1, 3 and
5 years but not at 10 years (21.5% against 17.4%).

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
pytest -q                                               # 14 API tests
uvicorn app.main:app --port 8000                        # open http://localhost:8000 (API docs: /docs)

# Frontend development with hot reload (keep uvicorn running)
cd ../frontend && npm install && npm run dev            # open http://localhost:5173
npm run build                                           # rebuilds frontend/dist
```

Try `520275` (275 Tampines St 22: 3-room and 4-room only, 12 storeys), `822270` (270B Punggol Field, 18 storeys) or `683297` (297C Choa Chu Kang Ave 2, where the Jurong Region Line's Choa Chu Kang West station opens 0.37 km away in 2028).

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
| GET | `/api/example` | The home page's example flat: baseline and slowdown predictions and its lease curve (not stored) |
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
- New and planned MRT stations: locations from the URA Master Plan 2025 Rail Station layer (data.gov.sg) and
  `cheeaun/sgraildata` (ODbL); opening dates from LTA news releases (each row names its source). JRL stages 2 and 3
  dates are assumptions until LTA confirms them.
- Scenario values: the project team's illustrative assumptions (`backend/data/raw/economic/scenarios.json`)

## Project layout

```
backend/
  app/        main.py (routes), estimator.py (valuation, block limits, future prices), outlook.py (market model),
              features.py, store.py, schemas.py
  pipeline/   prepare_data.py, train.py, train_outlook.py, build_mrt_stations.py (optional: refreshes the station list)
  data/raw/   transaction, location, economic and postal code data
  tests/      API tests
frontend/     React (Vite); src/components: Home, Notes, PredictForm, AddressInput, ResultView, OutlookPage, art (illustrations
              drawn from model output), ui, Footer; src/notes.js holds the three method notes
```

Predictions are indicative only and are not a formal valuation.
