# Property Insights – Future Price Prediction Prototype

Prototype for FYP **CSIT-26-S1-16, Interactive Website for Real Estate Price Prediction in Singapore**.
Visitors read about the product on the landing and features pages and create an account. Signed-in users start on a
dashboard shaped by their profile, enter an HDB flat's address or postal code (the form then only offers what exists
in that block, plus optional extra details such as renovations), and get today's estimated price and predictions for
1 and 3 years ahead (5 and 10 years with Premium), driven by Singapore's GDP growth, interest rates, inflation,
population, new housing supply and property cooling measures. The data and models update themselves every month.

## Users

| User | Can |
|---|---|
| Unregistered user (visitor) | Read the landing page, features and pricing, how it works and the method notes; see one fixed example flat; create an account (email verified first); log in; reset a forgotten password. Cannot enter an address or make a prediction |
| Registered user (Free) | Everything a visitor can, plus: dashboard from their profile; enter an address; extra property details; today's estimate with its range and factors; 1 and 3-year predictions (baseline); future outlook (baseline); save, label, reopen and remove predictions; keep owned or considered flats and predict them again; check an asking price; edit profile, change password, delete account; upgrade |
| Premium user | Everything a Registered user can, plus: 5 and 10-year predictions; every economic scenario; the market part split by driver; comparisons of towns, saved predictions and kept flats; PDF report; cancel or resume the plan |
| Administrator | Manage user accounts: open any user, edit their name, email and profile, change plan, role or status, send a password reset, sign them out or delete the account; add, edit and retire property detail categories; view site analytics and the admin log; view the automatic update record (read-only). Admins can use every Premium feature to support users. Admins do **not** train or publish models |
| Automated system | Each month: download new resale sales and the price index, retrain, test against the live model, publish only if as good or better, and record the run |

The server decides what each request gets (HTTP 401 `login_required`, 403 `premium_required` or `admin_required`);
the interface only reflects it.

## What is implemented

| Feature | In the prototype |
|---|---|
| Landing, features and pricing | Logged-out pages only: landing page with a fixed example flat and every feature, a features page grouped by task with a Registered vs Premium comparison table at the bottom, how it works, notes on the method. No address input for visitors |
| Creating an account | Three steps like a real product: (1) email → a 6-digit code is emailed; (2) code checked → the address is verified; (3) name, password, profile and terms → the account is created, already verified, and the user is signed in. Codes last 15 minutes, allow 5 tries, work once and are stored only as keyed hashes. A new code can be requested after 60 seconds (5 an hour per address). Signing up with a registered address emails its owner instead and shows the same screen, so nobody can test which addresses have accounts |
| Profile | Age range, marital status, gender, household size, what they are doing (buying, selling, investing, exploring), budget, 1–6 towns of interest, flat types, marketing choice. Editable on the account page |
| Dashboard | The signed-in home page. Built from the profile: the next step for their goal (sellers go straight to extra details), the towns they follow with median prices and a price trend, towns within a buyer's budget, HDB eligibility notes from marital status and age (with links to HDB), tips for sellers, the national market outlook, their latest saved predictions and, for Free users, what Premium adds. Gender is never used to choose content |
| Extra property details | Optional section of the prediction form: 12 starting categories in 3 groups (renovation; fittings and appliances; condition and position), such as kitchen and bathroom renovation, flooring, rewiring, carpentry, air-conditioner units, water heater, view, corner unit, facing a main road. Each answer moves the estimate by an administrator-set percentage (at most ±10% per answer, ±15% in total). Renovations can record the year done and wear off over their useful life. The result shows the model's estimate, each detail and the adjusted estimate separately; future prices show the details wearing off |
| Current price estimate | LightGBM valuation with a 90% range (MAPIE conformal) and SHAP factor explanation, adjusted to today's market level with the HDB Resale Price Index |
| Future price prediction | 1 and 3 years (Free); 5 and 10 years (Premium); each with a 90% range |
| Economic scenarios | Baseline for everyone; Premium compares Higher interest rates, Economic slowdown, Stronger growth, Tighter cooling measures and More housing supply |
| Prediction breakdown | Free: market growth vs lease ageing (and extra details wearing off). Premium: the market part split by driver |
| Dynamic form | Address or 6-digit postal code lookup. Flat types not in the block are turned off, storey ranges stop at the block's highest recorded floor, floor area is limited to the block's range for that flat type (±10%), and flat models come from the block |
| Validation | Repeated on the server: `flat_type_not_in_block`, `storey_above_block`, `floor_area_out_of_range`, `invalid_flat_model`, `unknown_detail`, `invalid_detail`, `premium_required` |
| Saved predictions | Every prediction belongs to the account that made it. Saving adds a bookmark (optional label); reopening shows the exact saved figures; removing deletes only the bookmark. A Free prediction gains the Premium details after upgrading (same model) |
| My properties | Keeps up to 20 flats as "I own it" or "I'm considering it". The details can be edited after a renovation (the address stays fixed) and the flat predicted again; every earlier result stays listed with the change and what caused it |
| Offer check | For a flat's asking price: how far it is from the estimate, the usual selling range (estimate ± the model's tested error), the budget from the profile, when the predicted value could cover the price plus Buyer's Stamp Duty, and the money needed if HDB values the flat at the price, the estimate or the low end of the range. A guide, not a valuation |
| Premium subscription | Plans page with a simulated payment (succeed, decline or service error; nothing is charged) and an idempotency key so a retry cannot pay twice. Premium renews every 30 days with a new simulated payment. Cancelling keeps it to the end of the paid period; it can be resumed before then without paying again |
| Comparison (Premium) | Two or three towns by flat type, or two or three saved predictions or kept flats side by side |
| Summary report (Premium) | One-page PDF of a prediction, including extra details |
| Account | Edit profile and name, change password, delete account (password needed; personal data and predictions are removed) |
| Forgotten password | Emailed 6-digit code; a reset signs out every device and sends a "password changed" email |
| Admin page | Overview (accounts, profile analytics in aggregate, predictions, data, live models, next automatic update, admin log); Users (search, plan, role, status) and a page for each user (details, profile, plan, payments, recent predictions, admin history, delete); Property categories (add, edit, retire; answers, effects and useful life); Automatic updates (schedule and run history, read-only) |
| Automatic monthly update | 03:00 Singapore time on the 1st of each month, in a background process. Downloads new HDB resale sales and Resale Price Index quarters from data.gov.sg, locates new blocks with OneMap, rebuilds the data in a staging folder and retrains. The new valuation model is published only if its error on the newest 9 months is no worse than the live model's (+0.1 point); the outlook model only if its 1-year back-test is within 1 point. Otherwise the live models stay. Each run is recorded. `python -m app.updater` runs it by hand |

## Email

| Setting | Used for |
|---|---|
| `BREVO_API_KEY` and `MAIL_FROM` | Brevo's HTTPS email API. Use this on Render's free plan, which blocks SMTP ports |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `MAIL_FROM` | Any SMTP server with STARTTLS (local runs, paid hosts) |
| Neither | **Demonstration mode**: nothing is sent; codes appear on screen during sign-up and password reset, only in the browser that signed up with that address, so nobody can read another person's reset code. The admin's reset codes are never shown. `MAIL_MODE=off` turns this off |

`SECRET_KEY` signs codes and sign-up tickets; set it in production so codes survive a restart.


### Changing product settings

Prices, prediction years, budget bands, the example flat and the source link are in `backend/app/settings.py`. These can also
be set as environment variables: `PREMIUM_PRICE_SGD`, `PREMIUM_PERIOD_DAYS`, `EXAMPLE_ADDRESS`, `EXAMPLE_FLAT_TYPE`,
`EXAMPLE_FLOOR_AREA`, `EXAMPLE_STOREYS`, `EXAMPLE_BLOCK`, `SOURCE_URL`. The stamp duty bands and loan limit used by the
offer check are there too, with links to IRAS and HDB; update them if the rules change. The pages read them, and every accuracy figure, from
`/api/meta`. Economic scenarios are in `data/raw/economic/scenarios.json`; extra property details are edited by admins.

## Security
- Accounts: the email address is verified before the account exists; each account row records `email_verified_at`.
- Passwords: scrypt with a random salt per account; at least 8 characters with a letter and a number.
- Sessions: a random 256-bit token in an HttpOnly, SameSite=Lax cookie (Secure over HTTPS); only its SHA-256 hash is stored.
  Sessions last 12 hours, or 30 days with "keep me logged in". Changing a password signs out other devices.
- Login: the same message for an unknown email and a wrong password; 5 failures per email (30 per client address)
  in 15 minutes locks further tries for that window.
- Cross-site requests: writes from another site's `Origin` are refused (HTTP 403 `cross_site_request`).
- A saved prediction can only be read, compared, reported on or deleted by its owner; others get 404.
- Admins never see or set passwords: a reset emails a code to the user. Changing an email signs the user out and notifies both addresses.
- Admin changes are written to an audit log shown on the admin page. Admins cannot remove their own admin role or
  disable themselves.
- Visitors cannot reach address search, block details, predictions, scenarios, outlook, categories or the dashboard (HTTP 401).
- Emailed codes: 6 digits, keyed hash only, 15 minutes, 5 tries, single use; request limits per address and per client.
- Responses never reveal whether an email address has an account (sign-up, login, forgotten password).
- The first admin comes from `ADMIN_EMAIL` and `ADMIN_PASSWORD`; no password is in the code.

## How a future price is calculated

```
today's price   = valuation model estimate × RPI(today) / RPI(model's market month)
                  (distance to MRT counts every station open today, including those opened since the data ended)
aged value      = valuation model re-run with the lease h years shorter, at today's market level
extra details   = × (1 + the details' share at the target date), each renovation wearing off over its useful life
new MRT         = + the measured gain (2.2% on the bundled data) if an announced station opens by the target date and brings the nearest MRT ≥ 0.3 km closer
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
rose **2.2%** relative to other flats of the same type in their town (95% range 1.5% to 3.0%, 148 blocks); the valuation
model's distance effect implies more (3.6%), so future stations add the measured gain instead. `app/mrt_effect.py` measures
it again whenever the valuation model is trained and stores it with the model.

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
pytest -q                                               # 78 tests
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

Set **ADMIN_EMAIL** and **ADMIN_PASSWORD** under the service's **Environment** tab (the Blueprint asks for them),
and **BREVO_API_KEY** and **MAIL_FROM** to send real email (leave them empty for test mode, where codes appear on screen). `SECRET_KEY` is
generated by Render. The automatic update runs inside the web service, so a free service that is asleep at 03:00 on
the 1st misses that month's run. A production deployment would run `python -m app.updater` from a scheduled job
(a Render cron job) with a lasting database and model folder instead.

The free service sleeps after 15 idle minutes, and its disk is not kept: **accounts and saved predictions are
cleared on each redeploy or restart**, and the admin account is recreated from the environment variables. For data
that lasts, attach a Render disk (paid) and point `APP_DB` at a file on it, or move the tables to PostgreSQL as in the
full design.

## API

| Access | Method | Path | Purpose |
|---|---|---|---|
| Anyone | GET | `/api/meta` | Product facts, towns by region, profile choices, model information, email mode |
| Anyone | GET | `/api/example` | The landing page's fixed example flat (not stored) |
| Anyone | POST | `/api/auth/signup/start`, `/api/auth/signup/verify`, `/api/auth/signup/complete` | Create an account: send code; check code (returns `signup_ticket`); name, password, `profile`, `accept_terms` |
| Anyone | POST | `/api/auth/login`, `/api/auth/logout`; GET `/api/auth/me` | Sign in and out; the signed-in account or `null` |
| Anyone | POST | `/api/auth/password/forgot`, `/api/auth/password/reset` | Email a reset code; set a new password with it |
| Demo mode | GET | `/api/demo/inbox?email=` | Messages "sent" to an address (demonstration mode only, for the browser that signed up with it) |
| Signed in | GET | `/api/dashboard` | The profile-based dashboard |
| Signed in | GET | `/api/addresses?q=`, `/api/blocks/{address or postal code}` | Address suggestions; block details that drive the form |
| Signed in | GET | `/api/categories` | Extra-detail categories offered on the form |
| Signed in | GET | `/api/scenarios`, `/api/outlook?scenario=` | Scenarios (with `locked`); HDB Resale Price Index history and forecast |
| Signed in | POST, GET | `/api/predictions`, `/api/predictions/{id}` | Predict (`property_type`, `address`, `flat_type`, `floor_area_sqm`, `storey_range`, optional `flat_model`, `scenario`, `details`); read back your own |
| Signed in | PUT, POST | `/api/account/profile`, `/api/account/password`, `/api/account/delete` | Profile; change password; delete account |
| Signed in | POST, GET, PATCH, DELETE | `/api/saved`, `/api/saved/{id}` | Bookmarks |
| Signed in | GET, POST, PATCH, DELETE | `/api/properties`, `/api/properties/{id}` | Kept flats, with the offer check when an asking price is set |
| Signed in | POST | `/api/properties/{id}/predict` | Predict a kept flat again, with or without changed details |
| Signed in | POST, GET | `/api/subscription`, `/api/subscription/cancel`, `/api/subscription/resume`, `/api/subscription/payments` | Simulated payment, cancellation, resuming, history |
| Premium | GET | `/api/predictions/{id}/report.pdf`, `/api/towns`, `/api/compare/towns`, `/api/compare/saved`, `/api/compare/flats` | Report and comparisons |
| Admin | GET, PATCH | `/api/admin/overview`, `/api/admin/users`, `/api/admin/users/{id}` | Overview and accounts |
| Admin | GET, PUT | `/api/admin/users/{id}` | One user: read everything, edit name, email and profile |
| Admin | POST | `/api/admin/users/{id}/password-reset`, `/sign-out`, `/delete` | Support actions on one user |
| Admin | GET, POST, PUT, PATCH | `/api/admin/categories`, `/api/admin/categories/{id}` | Property detail categories |
| Admin | GET | `/api/admin/updates` | Automatic update schedule and history (read-only) |
| Anyone | GET | `/api/health` | Live model IDs |

Validation problems return `{code, message, field, suggestions}` so the form can point at the field.

## Differences from the full design

| Full design | Prototype | Why |
|---|---|---|
| HDB, condominium and landed | HDB only | URA private transaction data is not included |
| OneMap search | Offline list of 9,576 HDB blocks with postal codes (new blocks are located with OneMap during the monthly update) | No API key needed to run it |
| Firebase Authentication | Accounts in the app's own database (scrypt hashes, server-side sessions, emailed codes) | No Firebase project or keys needed |
| PostgreSQL | SQLite with the same tables | Runs with no database server |
| Scheduled job for the monthly update | A background thread in the web service starts the update process | One free service; same `app.updater` code a scheduled job would run |
| Extra-detail effects learned from data | Administrator-set effects, capped and shown separately from the model | Sale records do not include renovations or fittings |
| Highest floor from HDB property data | Highest floor recorded in resales since 2017 | Same data source as the model |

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
              features.py, store.py (predictions, saved), properties.py (kept flats, offer check), accounts.py (sign-up, verification, sessions, profiles,
              plans, audit), mailer.py (email), details.py (extra property details), dashboard.py,
              updater.py (monthly automatic update), insights.py (town comparison), report.py (PDF report), schemas.py
  pipeline/   prepare_data.py, train.py, train_outlook.py, build_mrt_stations.py (optional: refreshes the station list)
  data/raw/   transaction, location, economic and postal code data
  tests/      test_api.py (visitor limits, predictions), test_accounts.py (sign-up, login, reset, profile, saving,
              payments, Premium), test_dashboard_details.py, test_admin_updates.py (admin, automatic update),
              test_properties.py (kept flats, offer check)
frontend/     React (Vite); src/components: Home, Notes, PredictForm, AddressInput, ResultView, OutlookPage, AccountPage,
              SavedPage, PropertiesPage, PropertyPage, OfferCheck, ComparePage, PremiumPage, AdminPage, AdminUser, art (illustrations drawn from model output), ui, Footer;
              src/notes.js holds the three method notes
```

Predictions are indicative only and are not a formal valuation.
