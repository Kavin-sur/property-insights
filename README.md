# Property Insights – Future Price Prediction Prototype

Prototype for FYP **CSIT-26-S1-16, Interactive Website for Real Estate Price Prediction in Singapore**.
A user enters an HDB flat's address or postal code. The form then only offers what exists in that block, and the
site returns today's estimated price plus predictions for 1, 3, 5 and 10 years ahead, driven by Singapore's GDP
growth, interest rates, inflation, population, new housing supply and property cooling measures.

## What is implemented

| Requirement Specification | In the prototype |
|---|---|
| Current price estimate | LightGBM valuation with a 90% range (MAPIE conformal) and SHAP factor explanation, adjusted to today's market level with the HDB Resale Price Index |
| Future price prediction | 1 and 3 years (Free) and 5 and 10 years (Premium), each with a 90% range |
| Economic scenarios | Baseline for everyone; Premium compares Higher interest rates, Economic slowdown, Stronger growth, Tighter cooling measures and More housing supply |
| Prediction breakdown | Free: market growth vs lease ageing. Premium: the market part split by driver |
| Dynamic form | Address or 6-digit postal code lookup. Flat types not in the block are turned off, storey ranges stop at the block's highest recorded floor, floor area is limited to the block's range for that flat type (±10%), and flat models come from the block |
| Validation | Repeated on the server: `flat_type_not_in_block`, `storey_above_block`, `floor_area_out_of_range`, `invalid_flat_model`, `premium_required` |
| Future outlook screen | Property timeline baseline vs scenario, factor breakdown, national HDB Resale Price Index history and forecast |
| Home page and notes | Introduces the product with a live example flat, the comparison with other portals, data sources and three notes on the method (testing, new MRT stations, remaining lease) |
| Prediction snapshots | Each prediction and its future rows (`future_prediction` table) are stored per anonymous guest session |
| Accounts | Create an account, log in (with "keep me logged in"), log out, change password. Free, Premium and admin accounts |
| Saved predictions | Estimates made while signed in belong to the account; guest estimates are claimed at sign-in with the same guest token. Saving adds a bookmark (optional label); reopening shows the exact saved figures; removing deletes only the bookmark |
| Premium subscription | Plans page with a simulated payment (succeed, decline or service error; nothing is charged) and an idempotency key so a retry cannot pay twice. Premium comes from the active subscription; cancelling keeps it to the end of the paid period, and paying again resumes it |
| Comparison (Premium) | Two or three towns by flat type (recent median price, price at today's level, price per sqm, sales, floor area, lease left, 3-year change, quarterly price chart), or two or three saved predictions side by side with the differences |
| Summary report (Premium) | One-page PDF of a prediction: property, today's estimate and range, future prices and scenario, chart, factors, accuracy and limitations |
| Admin page | Overview (accounts, saved predictions, data and models in use, admin log), accounts (change plan, role or status; disabling signs the user out), models (publish a trained version) |

## Accounts and roles

| Account | Gets |
|---|---|
| No account | Today's price, 1 and 3-year baseline predictions, the outlook page, notes |
| Free account | The above, plus saving, reopening and deleting predictions |
| Premium | Also the 5 and 10-year predictions, every scenario, the full factor breakdown, comparisons and the PDF report |
| Admin | Every Premium feature, plus the admin page |

The server decides what each request gets from the signed-in account (HTTP 403 `premium_required` or `admin_required`);
the interface only reflects it.

**Tables** follow Section 9.2 of the Requirement Specification: `app_user`, `subscription`, `sim_payment`,
`prediction` (with `claimed_at`), `future_prediction` and `saved_prediction`, with the same keys and rules
(one active subscription per user, a succeeded payment must link to a subscription of the same user, a bookmark
can only point at an estimate its user owns). Premium is never stored on the account: it is an active
subscription whose period has not ended. Differences, because sign-in does not use Firebase here:
`app_user.password_hash` replaces `firebase_uid`, and `user_session` replaces verified Firebase ID tokens.
`app_user.status` and `admin_audit` support the keep-in-view admin user management.

**The first admin** is created when the server starts, from environment variables. Set them before starting:

```bash
export ADMIN_EMAIL=admin@example.com ADMIN_PASSWORD='choose-a-strong-one' ADMIN_NAME='Site admin'
```

Admins can then make other accounts Premium or admin from the admin page.

**Security**
- Passwords: scrypt with a random salt per account; at least 8 characters with a letter and a number.
- Sessions: a random 256-bit token in an HttpOnly, SameSite=Lax cookie (Secure over HTTPS); only its SHA-256 hash is stored.
  Sessions last 12 hours, or 30 days with "keep me logged in". Changing a password signs out other devices.
- Login: the same message for an unknown email and a wrong password; 5 failures per email (30 per client address)
  in 15 minutes locks further tries for that window.
- Cross-site requests: writes from another site's `Origin` are refused (HTTP 403 `cross_site_request`).
- A saved prediction can only be read, compared, reported on or deleted by its owner; others get 404.
- Admin changes are written to an audit log shown on the admin page. Admins cannot remove their own admin role or
  disable themselves.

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
pytest -q                                               # 38 API tests
ADMIN_EMAIL=admin@example.com ADMIN_PASSWORD=Admin-pass-1 uvicorn app.main:app --port 8000
                                                        # open http://localhost:8000 (API docs: /docs)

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

Set **ADMIN_EMAIL** and **ADMIN_PASSWORD** under the service's **Environment** tab (the Blueprint asks for them).

The free service sleeps after 15 idle minutes, and its disk is not kept: **accounts and saved predictions are
cleared on each redeploy or restart**, and the admin account is recreated from the environment variables. For data
that lasts, attach a Render disk (paid) and point `APP_DB` at a file on it, or move the tables to PostgreSQL as in the
full design.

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
| GET | `/api/predictions/{id}` | Read back a prediction (the guest session that made it, or the account that saved it) |
| GET | `/api/predictions/{id}/report.pdf` | One-page PDF summary report (Premium) |
| POST | `/api/auth/register`, `/api/auth/login`, `/api/auth/logout` | Accounts. Login body: `email`, `password`, `remember` |
| GET | `/api/auth/me` | The signed-in account, or `null` |
| POST | `/api/account/password` | Change password |
| POST, GET | `/api/subscription`, `/api/subscription/cancel`, `/api/subscription/payments` | Simulated payment (`request_key` UUID, `scenario`: `succeed`, `decline` or `error`), cancellation, payment history |
| POST, GET, PATCH, DELETE | `/api/saved`, `/api/saved/{id}` | Bookmark an estimate you own (optional `label`), list, relabel, remove the bookmark |
| GET | `/api/towns`, `/api/compare/towns?town=&town=&flat_type=` | Town comparison (Premium) |
| GET | `/api/compare/saved?id=&id=` | Saved prediction comparison (Premium) |
| GET, PATCH, POST | `/api/admin/overview`, `/api/admin/users`, `/api/admin/users/{id}`, `/api/admin/models`, `/api/admin/models/activate` | Admin page (admins only) |
| GET | `/api/health` | Active model IDs |

Validation problems return `{code, message, field, suggestions}` so the form can point at the field.

## Differences from the full design

| Full design | Prototype | Why |
|---|---|---|
| HDB, condominium and landed | HDB only | URA private transaction data is not included |
| OneMap search | Offline list of 9,576 HDB blocks with postal codes | No API key or network needed |
| Firebase Authentication | Accounts in the app's own database (scrypt hashes, server-side sessions) | No Firebase project or keys needed to run it |
| Password reset by email | Change password while logged in | Needs an email service |
| Admin data import, training and scenario editing | Admins publish already-trained model versions; data and training run through `pipeline/` | Training takes minutes and needs the raw data on the server |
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
              features.py, store.py (predictions, saved), accounts.py (accounts, sessions, plans, audit),
              insights.py (town comparison), report.py (PDF report), schemas.py
  pipeline/   prepare_data.py, train.py, train_outlook.py, build_mrt_stations.py (optional: refreshes the station list)
  data/raw/   transaction, location, economic and postal code data
  tests/      API tests (test_api.py: predictions; test_accounts.py: accounts, saving, comparison, report, admin)
frontend/     React (Vite); src/components: Home, Notes, PredictForm, AddressInput, ResultView, OutlookPage, AccountPage,
              SavedPage, ComparePage, PremiumPage, AdminPage, art (illustrations drawn from model output), ui, Footer;
              src/notes.js holds the three method notes
```

Predictions are indicative only and are not a formal valuation.
