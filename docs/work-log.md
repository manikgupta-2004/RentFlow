# Work Log

## Session 1
- **Date:** 2026-12-03
- **Session:** Session 1 — Project Setup, Architecture & Database Schema
- **Start time:** 21:41 IST
- **End time:** 22:06 IST
- **Actual duration:** ~10 minutes active work (`21:41`–`21:47 IST` scaffolding/schema/docs, `22:04`–`22:06 IST` GitHub repo creation & incremental commits; local MySQL execution still pending user's `backend/.env` DB password)
- **Tasks performed:**
  - Inspected workspace and located starter package at `/Users/manikgupta/Downloads/takehome-07-property-rental`.
  - Copied supplied `README.md`, `SUBMISSION.md`, `.gitignore`, and `docs/` templates into `/Users/manikgupta/Desktop/RentFlow`.
  - Created project directory layout (`backend/`, `frontend/`, `docs/`).
  - Created Python virtual environment (`venv/`) and installed `Flask`, `Flask-JWT-Extended`, `Flask-Bcrypt`, `Flask-CORS`, `mysql-connector-python`, and `python-dotenv`.
  - Implemented initial Flask configuration (`backend/app/config.py`, `backend/app/db.py`, `backend/app/__init__.py`, `backend/run.py`, `backend/.env.example`).
  - Designed and wrote MySQL schema (`backend/sql/schema.sql`) with 7 relational tables, constraints, indexes, and append-only triggers on `maintenance_history`.
  - Populated initial `docs/architecture.md`, `docs/schema.md`, `docs/plan.md`, `docs/decisions.md`, and `docs/ai-prompts.md` preserving all template questions.
- **Files changed:**
  - Copied: `README.md`, `SUBMISSION.md`, `.gitignore`, `docs/*`
  - Created: `backend/requirements.txt`, `backend/.env.example`, `backend/run.py`, `backend/app/__init__.py`, `backend/app/config.py`, `backend/app/db.py`, `backend/sql/schema.sql`, `docs/work-log.md`
  - Updated: `docs/architecture.md`, `docs/schema.md`, `docs/plan.md`, `docs/decisions.md`, `docs/ai-prompts.md`
- **Tests executed:**
  - Verified `Flask-Bcrypt` password hashing compatibility on Python 3.13 (`ok: True`).
  - Smoke-tested Flask app factory & `GET /api/health` via `app.test_client()` (`503 {'database': 'error: ProgrammingError', 'grace_period_days': 5, 'status': 'degraded'}` — expected while `backend/.env` is not yet configured).
- **Problems encountered:**
  1. `/Users/manikgupta/Desktop/RentFlow` was initially empty because the assignment starter directory was in `~/Downloads/takehome-07-property-rental`.
  2. Local MySQL `root@localhost` requires a password (`ERROR 1045`), and global `git config user.name` / `user.email` are not set yet.
- **Solutions:**
  1. Copied starter files from `~/Downloads/takehome-07-property-rental` into the workspace while keeping templates intact.
  2. Created public GitHub repository `https://github.com/manikgupta-2004/RentFlow`, configured local Git author identity, and pushed incremental Session 1 commits; local `schema.sql` execution remains pending user's `backend/.env` DB credentials.
- **Git commit references:** `6755115`, `0cdfcc3`, `4b163be` (plus `docs/` commit pushed to `main` on `origin`).

## Session 2
- **Date:** 2026-12-04
- **Session:** Session 2 — Authentication, RBAC & Property Units
- **Start time:** 15:20 IST
- **End time:** 16:08 IST (including local MySQL setup & browser verification)
- **Actual duration:** ~20 minutes total (`15:20`–`15:24 IST` coding & unit tests; `15:52`–`16:08 IST` local `.env`, MySQL `root` reset/schema load, server startup, and live browser verification)
- **Tasks performed:**
  - Implemented `backend/app/auth/decorators.py` (`load_authenticated_user`, `@role_required`) enforcing active-user checks and role restrictions on the server.
  - Implemented `backend/app/auth/routes.py` (`/api/auth/register` with bootstrap-first-manager + manager-only creation, `/api/auth/login` with bcrypt + JWT, `/api/auth/me`, `/api/auth/contractors`, `/api/auth/bootstrap-status`).
  - Registered blueprints and uniform JSON JWT error handlers in `backend/app/__init__.py`.
  - Implemented manager-only unit endpoints in `backend/app/units/routes.py` (list with active/archived filter & search, detail view with requests/payments, create, edit, archive, restore).
  - Built Bootstrap 5 + Vanilla JS login page (`frontend/index.html`) and unified role-aware dashboard shell + Units UI (`frontend/dashboard.html`, `frontend/css/styles.css`, `frontend/js/api.js`, `frontend/js/auth.js`, `frontend/js/units.js`).
  - Created and ran automated tests in `backend/tests/test_session2_auth_units.py` using an in-memory `FakeCursor` DB stub.
  - Configured local `backend/.env` (gitignored), loaded `backend/sql/schema.sql` into MySQL `rentflow` (7 tables + 2 triggers), verified `/api/health` (`200 OK`), and verified live First-Time Setup + Manager Dashboard in Chrome (`http://127.0.0.1:5500`).
- **Files changed:**
  - Modified: `backend/app/__init__.py`, `docs/decisions.md`, `docs/plan.md`, `docs/ai-prompts.md`, `docs/work-log.md`
  - Created: `backend/app/auth/__init__.py`, `backend/app/auth/decorators.py`, `backend/app/auth/routes.py`, `backend/app/units/__init__.py`, `backend/app/units/routes.py`, `frontend/index.html`, `frontend/dashboard.html`, `frontend/css/styles.css`, `frontend/js/api.js`, `frontend/js/auth.js`, `frontend/js/units.js`, `backend/tests/test_session2_auth_units.py` (plus local gitignored `backend/.env`)
- **Tests executed:**
  - `./venv/bin/python -m unittest discover -s backend/tests -v`: 6 tests ran in 4.027s, all passed (`OK`), using an in-memory DB stub (`FakeCursor`) for `db_cursor`.
  - Live MySQL & Flask smoke check: `GET /api/health` -> `200 {'database': 'ok', 'grace_period_days': 5, 'status': 'ok'}`, `GET /api/auth/bootstrap-status` -> `200 {'needs_bootstrap': True}`.
  - Live browser verification: Created initial Property Manager account via First-Time Setup and loaded Properties / Units dashboard at `http://127.0.0.1:5500/dashboard.html`.
- **Problems encountered:**
  1. Local MySQL `root@localhost` rejected the initial password with `ERROR 1045 (28000)`, and the MySQL System Settings preference pane was not installed.
  2. Initial test run failed on `FakeCursor` referencing `self._user_seq` instead of `self.store._user_seq` and flagged `datetime.utcnow()` deprecation warnings.
- **Solutions:**
  1. Unloaded `com.oracle.oss.mysql.mysqld.plist` and reset local `root@localhost` password via `mysqld --init-file`, then loaded `backend/sql/schema.sql` cleanly.
  2. Fixed `FakeCursor` sequence attributes and updated timestamps to `datetime.now(timezone.utc)` in `backend/tests/test_session2_auth_units.py`.
- **Git commit references:** `3a0cb10`, `686451e`, `8409121`, `f659e2a`, `d73e021` (plus Session 2 verification log update on `main`).

## Session 3
- **Date:** 2026-12-04
- **Session:** Session 3 — Rent Payments, Bulk Import & CSV Rent Roll Export
- **Start time:** 16:39 IST
- **End time:** 16:43 IST
- **Actual duration:** ~4 minutes (estimated target: 2 hours)
- **Tasks performed:**
  - Implemented `backend/app/rent/service.py` (`parse_billing_month`, `parse_positive_money`, `classify_rent_payment`, `is_month_overdue`).
  - Implemented manager-only rent APIs in `backend/app/rent/routes.py`: `GET /api/rent/roll`, `GET /api/rent/payments`, `POST /api/rent/payments`, `POST /api/rent/bulk`, and `GET /api/rent/export-csv` (with CSV formula-injection neutralization).
  - Registered `rent_bp` in `backend/app/__init__.py`.
  - Built Rent Management, Bulk Payments (CSV upload or line input + per-unit report), and Reports CSV Export UI in `frontend/dashboard.html` and `frontend/js/rent.js`, removing rent DOM sections for contractor users.
  - Added automated rent & transaction tests in `backend/tests/test_session3_rent.py` and verified live MySQL queries against an isolated `rentflow_test` DB.
- **Files changed:**
  - Modified: `backend/app/__init__.py`, `frontend/dashboard.html`, `docs/decisions.md`, `docs/plan.md`, `docs/ai-prompts.md`, `docs/work-log.md`
  - Created: `backend/app/rent/__init__.py`, `backend/app/rent/service.py`, `backend/app/rent/routes.py`, `frontend/js/rent.js`, `backend/tests/test_session3_rent.py`
- **Tests executed:**
  - `./venv/bin/python -m unittest discover -s backend/tests -v`: 13 tests ran in 7.831s, all passed (`OK`, using `FakeCursor` / `FakeTxConn` stubs for DB tests plus direct unit tests for `rent/service.py`).
  - Live MySQL 26.7.0 integration smoke check (`rentflow_test` DB created from `schema.sql`, tested bulk import, duplicate `409`, rent roll summary, CSV export, then dropped): passed (`LIVE_MYSQL_SESSION3_OK`).
- **Problems encountered:**
  1. Initial test run exceeded 5s synchronous wait due to real bcrypt hashing across test cases and backgrounded cleanly.
  2. Live smoke script's 20-byte test JWT key triggered PyJWT's `InsecureKeyLengthWarning` (real `.env` uses a 64-char hex secret).
- **Solutions:**
  1. Waited for background test completion and verified all 13 tests passed.
  2. Verified `backend/.env` already uses a 64-char `JWT_SECRET_KEY`.
- **Git commit references:** `f9414e6`, `ea115ce`, `8520f71` (plus Session 3 `docs/` commit pushed to `main`).

## Session 4
- **Date:** 2026-12-05
- **Session:** Session 4 — Maintenance Requests, Lifecycle Rules, Assignments & Immutable History
- **Start time:** 13:27 IST
- **End time:** 13:31 IST
- **Actual duration:** ~4 minutes (estimated target: 2 hours)
- **Tasks performed:**
  - Implemented `backend/app/maintenance/service.py` (`normalize_priority`, `normalize_status`, `validate_status_transition`, `append_history`).
  - Implemented `backend/app/maintenance/routes.py` covering unit-options (without rent data), request listing/details, creation (manager & contractor), editing description/priority, lifecycle transitions (requiring `>= 1` contractor for `Scheduled`, reopening `Resolved -> Triaged`), manager-only contractor assign/unassign, append-only notes, and `403` tampering guards on history routes.
  - Registered `maintenance_bp` in `backend/app/__init__.py`.
  - Built Maintenance Requests view, Request Detail + Immutable Timeline modal, and Manager Contractors directory/creation view in `frontend/dashboard.html` and `frontend/js/maintenance.js`.
  - Added automated tests in `backend/tests/test_session4_maintenance.py` and verified MySQL immutability triggers against live `rentflow_test` DB.
- **Files changed:**
  - Modified: `backend/app/__init__.py`, `frontend/dashboard.html`, `docs/decisions.md`, `docs/plan.md`, `docs/ai-prompts.md`, `docs/work-log.md`
  - Created: `backend/app/maintenance/__init__.py`, `backend/app/maintenance/service.py`, `backend/app/maintenance/routes.py`, `frontend/js/maintenance.js`, `backend/tests/test_session4_maintenance.py`
- **Tests executed:**
  - `./venv/bin/python -m unittest discover -s backend/tests -v`: 17 tests ran in 12.246s, all passed (`OK`, using in-memory cursor stubs for DB routes + direct service unit tests).
  - Live MySQL 26.7.0 integration smoke check (`rentflow_test` DB created from `schema.sql`, tested full lifecycle `Reported -> Triaged -> Scheduled -> Resolved -> Triaged`, contractor assignment check, and verified `BEFORE UPDATE` / `BEFORE DELETE` triggers block direct SQL tampering on `maintenance_history`, then dropped `rentflow_test`): passed (`LIVE_MYSQL_SESSION4_OK`).
- **Problems encountered:**
  1. Ensuring contractors can select a unit when creating a request without accessing `/api/units` (which carries `monthly_rent` and tenant info).
- **Solutions:**
  1. Added `GET /api/maintenance/unit-options` returning only `id`, `unit_number`, and `address` for active units.
- **Git commit references:** `09a03ac`, `2931b16`, `721b6fa` (plus Session 4 `docs/` commit pushed to `main`).

## Session 5
- **Date:** 2026-12-06
- **Session:** Session 5 — Search/Filtering, Dashboard Chart.js & Rent Alerts
- **Start time:** 21:46 IST
- **End time:** 21:54 IST
- **Actual duration:** ~8 minutes (estimated target: 2 hours)
- **Tasks performed:**
  - Extended `GET /api/maintenance` with server-side description search (`LIKE`), filters (`unit_id`, `status`, `priority`, `contractor_id`), whitelisted sorting (`created_at`, `priority`, `status`), `LIMIT/OFFSET` pagination, and `total` match count.
  - Implemented `backend/app/dashboard/routes.py` (`GET /api/dashboard/summary`) returning real MySQL KPIs (`open_requests`, `overdue_units_this_month`, `requests_resolved_this_week`, `total_rent_collected_this_month`) and 3 Chart.js datasets (`by_status`, `by_contractor`, `resolved_last_8_weeks`) for managers, and maintenance-only scoped metrics for contractors.
  - Added `get_active_rent_alerts()` in `backend/app/rent/service.py` and `/api/rent/alerts` + `/api/rent/alerts/dismiss` in `backend/app/rent/routes.py` with month-specific dismissal persistence.
  - Built `frontend/js/dashboard.js` (Chart.js integration) and updated `frontend/dashboard.html`, `frontend/js/maintenance.js`, and `frontend/js/rent.js` with filter/pagination controls, live alert badge, and Rent Alerts management UI.
  - Created and ran live MySQL integration tests in `backend/tests/test_session5_search_dashboard_alerts.py`.
- **Files changed:**
  - Modified: `backend/app/__init__.py`, `backend/app/maintenance/routes.py`, `backend/app/rent/routes.py`, `backend/app/rent/service.py`, `frontend/dashboard.html`, `frontend/js/maintenance.js`, `frontend/js/rent.js`, `backend/tests/test_session4_maintenance.py`, `docs/decisions.md`, `docs/plan.md`, `docs/ai-prompts.md`, `docs/work-log.md`
  - Created: `backend/app/dashboard/__init__.py`, `backend/app/dashboard/routes.py`, `frontend/js/dashboard.js`, `backend/tests/test_session5_search_dashboard_alerts.py`
- **Tests executed:**
  - `./venv/bin/python -m unittest discover -s backend/tests -v`: 20 tests ran in 16.377s, all passed (`OK`), including 3 live MySQL 26.7.0 integration tests in `test_session5_search_dashboard_alerts.py` verifying multi-page search/filter/sort, dashboard KPIs/charts & contractor isolation, and rent alert dismissal + next-month reappearance.
- **Problems encountered:**
  1. Initial `Session5LiveMySQLTests.setUp` raised `RuntimeError: Working outside of application context` when calling `db_cursor()` directly.
- **Solutions:**
  1. Wrapped `db_cursor()` table reset in `with self.app.app_context():` and re-ran all 20 tests cleanly.
- **Git commit references:** `8a2c410`, `49d67ce`, `d213e63`, `17c66e3` (plus Session 5 `docs/` commit pushed to `main`).

## Session 6
- **Date:** 2026-12-07
- **Session:** Session 6 — End-to-End QA, Security Testing, Demo Seeding & Deployment Prep
- **Start time:** 15:35 IST
- **End time:** 15:40 IST
- **Actual duration:** ~5 minutes (estimated target: 2 hours; public cloud deployment pending user's free-tier Render/Vercel/MySQL setup)
- **Tasks performed:**
  - Created idempotent demo data seeder `backend/sql/seed_demo.py` (1 manager, 3 contractors, 6 units including 1 archived with historical data, multi-month payments, and 6 requests across all lifecycle stages & priorities).
  - Created comprehensive live-MySQL E2E & RBAC test suite `backend/tests/test_session6_e2e_security.py` covering all 13 mandatory QA scenarios from Section 9.
  - Added optional MySQL TLS/SSL configuration (`DB_SSL_CA`, `DB_SSL_CA_PEM`, `DB_SSL_DISABLED`) in `backend/app/config.py` and `db.py`, created `backend/sql/init_db.py` for cloud MySQL initialization, and added `frontend/js/config.js` for environment-aware API base URLs.
  - Finalized `docs/architecture.md`, `docs/decisions.md`, `docs/plan.md`, `docs/ai-prompts.md`, `docs/deployment.md`, `docs/work-log.md`, and `SUBMISSION.md`.
- **Files changed:**
  - Created: `backend/sql/seed_demo.py`, `backend/sql/init_db.py`, `backend/tests/test_session6_e2e_security.py`, `frontend/js/config.js`, `docs/deployment.md`
  - Modified: `backend/app/config.py`, `backend/app/db.py`, `backend/.env.example`, `frontend/index.html`, `frontend/dashboard.html`, `docs/architecture.md`, `docs/decisions.md`, `docs/plan.md`, `docs/ai-prompts.md`, `docs/work-log.md`, `SUBMISSION.md`
- **Tests executed:**
  - Tested `backend/sql/init_db.py` on a fresh `rentflow_init_test` database (`Initialized schema cleanly`).
  - `./venv/bin/python -m unittest discover -s backend/tests -v`: 22 tests ran in 18.633s, all passed (`OK`), including live MySQL verification of all 13 Section 9 QA/security scenarios.
- **Problems encountered:**
  1. Production WSGI server (`gunicorn`) is needed on Render, but adding unapproved packages violates the technology approval rule.
- **Solutions:**
  1. Left `requirements.txt` unchanged and documented `gunicorn` in `docs/deployment.md` to confirm with the user before adding and deploying.
- **Git commit references:** `7637a5f`, `b978e63`, `1ee1fb4` (plus Session 6 `docs/` & `SUBMISSION.md` commit pushed to `main`).
- **Session 6 UI follow-up (21:46–21:56 IST):** Added responsive RentFlow Home landing page (`frontend/index.html`), custom apartment building SVG illustration (`frontend/assets/rentflow-building.svg`), and redesigned dedicated split-screen login portals (`frontend/owner-login.html`, `frontend/contractor-login.html`, with `login.html` redirect shim and role-mismatch checks in `frontend/js/auth.js`).
- **Multi-Owner Sign Up & Isolation follow-up (2026-12-08):** Added `owner_id` multi-owner workspace scoping across MySQL schema (`backend/sql/schema.sql`), all Flask blueprints (`auth`, `units`, `rent`, `maintenance`, `dashboard`), and `seed_demo.py`; enabled public **Owner Sign Up** on `frontend/index.html` and `frontend/owner-login.html` (while keeping contractors manager-created); updated fake cursor unit tests and added live-MySQL `test_multi_owner_signup_and_workspace_isolation` (`./venv/bin/python -m unittest discover -s backend/tests -v`: 23 tests passed in 21.310s).
- **Live Cloud Deployment (2026-12-08):** Provisioned TiDB Cloud Serverless MySQL (`gateway01.ap-southeast-1.prod.aws.tidbcloud.com:4000/test`), initialized schema & demo seed (`4` users, `6` units, `6` requests), deployed Flask + Gunicorn backend to Render (`https://rentflow-ud8j.onrender.com`, verified `/api/health` + `/api/auth/login`), and deployed static frontend to Vercel (`https://rentflow-frontend-mocha.vercel.app`); updated `SUBMISSION.md`.
- **Final Visual Polish — Theme A (2026-12-08):** Applied Architectural Forest (`#0F3D3E`) and Warm Cream (`#FAF8F5`) palette with Terracotta/Amber accents (`#C2410C` / `#D97706`), Plus Jakarta Sans / DM Sans / JetBrains Mono (`tabular-nums`) typography, custom inline SVG brand mark & `frontend/assets/favicon.svg`, blueprint-grid hero & split auth banners, rethemed `rentflow-building.svg`, top-accent KPI cards, and matching Chart.js palette across `frontend/` with zero backend or dependency changes.
- **Navigation UX, README & Final Submission Audit (2026-12-08):** Linked sidebar RentFlow emblem to `index.html`, added smooth desktop/mobile `☰` sidebar collapse toggle (`dashboard.html`, `styles.css`, `auth.js`), rewrote `README.md` with live links & setup instructions, verified live multi-owner portfolio data (units, contractors, bulk rent, maintenance charts, rent alerts) on Vercel (`https://rentflow-frontend-mocha.vercel.app`), and synchronized `SUBMISSION.md` and `docs/`.
