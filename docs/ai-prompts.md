# AI prompts

The prompts you actually used, in the order you used them, grouped by what you were trying to achieve. For each significant one: what you asked, what you got back, and what you had to correct.

Include at least one prompt that produced something wrong, and what you did about it.

If you did not use AI at all, say so here, and describe your process instead.

## Session 1 — Project inspection, architecture, and schema setup

### Prompt
Provided the Master Prompt for BUSY Infotech Assignment 07 (RentFlow) and asked the assistant to inspect the workspace, locate the assignment ZIP/templates, confirm the stack, propose the directory structure and MySQL schema, and start Session 1 without jumping ahead.

### What you got
The assistant inspected `/Users/manikgupta/Desktop/RentFlow`, found it empty, checked `~/Desktop`, `~/Downloads`, and `~/Documents`, and paused before creating files so the supplied templates wouldn't be overwritten. It also proposed the directory structure, 7-table MySQL schema, and Flask/Bootstrap architecture.

### What you corrected
Pointed the assistant directly to `/Users/manikgupta/Downloads/takehome-07-property-rental` (and shared the assignment email screenshots) because the extracted starter folder was named `takehome-07-property-rental` rather than `RentFlow` or a `.zip`. Once pointed there, the assistant copied the starter files (`README.md`, `SUBMISSION.md`, `.gitignore`, and `docs/` templates) into `/Users/manikgupta/Desktop/RentFlow` and proceeded with Session 1 scaffolding.

## Session 2 — Authentication, RBAC, and unit management

### Prompt
Asked the assistant to start Session 2: implement registration/login, bcrypt hashing, JWT auth, manager/contractor RBAC middleware, login UI, unit CRUD + archive/restore, and role restriction tests.

### What you got
The assistant implemented `backend/app/auth/` (`decorators.py`, `routes.py`), `backend/app/units/routes.py`, the login and role-aware units UI (`frontend/index.html`, `frontend/dashboard.html`, `frontend/js/*`, `frontend/css/styles.css`), and `backend/tests/test_session2_auth_units.py`.

### What you corrected
The first test run failed with `AttributeError: 'FakeCursor' object has no attribute '_user_seq'` in the test stub (`self._user_seq` vs `self.store._user_seq`), and emitted `datetime.utcnow()` deprecation warnings on Python 3.13. Corrected both in `test_session2_auth_units.py` and expanded test coverage to 6 passing tests.

## Session 3 — Rent tracking, bulk payments, and CSV export

### Prompt
Asked the assistant to start Session 3: implement single and monthly rent payment recording, matched/underpaid/overpaid classification, transaction-safe bulk rent processing, CSV rent roll export, Rent/Bulk UI, and edge-case tests.

### What you got
The assistant implemented `backend/app/rent/service.py` and `routes.py`, updated `frontend/dashboard.html` and `frontend/js/rent.js`, added `backend/tests/test_session3_rent.py` (13 total tests passing), and verified live MySQL execution using an isolated `rentflow_test` database.

### What you corrected
During live MySQL verification, `PyJWT` emitted an `InsecureKeyLengthWarning` for a short 20-byte test secret in the smoke-check script, and `rent_bp` needed spreadsheet formula-character neutralization (`_csv_safe`) on CSV exports so tenant names starting with `=`/`+`/`-`/`@` cannot trigger formula injection in Excel/Sheets.

## Session 4 — Maintenance lifecycle, contractor assignments, and immutable history

### Prompt
Asked the assistant to start Session 4: implement maintenance request creation, description/priority editing, the `Reported -> Triaged -> Scheduled -> Resolved` (and `Resolved -> Triaged`) lifecycle, many-to-many contractor assignments, immutable `maintenance_history` + notes, and automated tests.

### What you got
The assistant implemented `backend/app/maintenance/service.py` and `routes.py`, built `frontend/js/maintenance.js` and Maintenance/Contractors views + detail/timeline modal in `frontend/dashboard.html`, added `backend/tests/test_session4_maintenance.py` (17 tests passing), and ran a live MySQL integration check verifying DB `BEFORE UPDATE`/`BEFORE DELETE` triggers block SQL tampering on `maintenance_history`.

### What you corrected
Ensured contractors use a dedicated rent-free `/api/maintenance/unit-options` endpoint (rather than `/api/units`) so Goal 3 request creation never exposes `monthly_rent`, and added explicit `403` route handlers on `PUT`/`PATCH`/`DELETE` `/api/maintenance/<id>/history` alongside the MySQL triggers. Also updated contractor currency feedback from Session 3 (`USD` -> `INR ₹`) in `decisions.md`.

## Session 5 — Server-side search/filter, Dashboard Chart.js, and Rent Alerts

### Prompt
Asked the assistant to start Session 5: implement server-side maintenance search/filtering/sorting/pagination (Goal 6), real-DB Dashboard KPIs and Chart.js visualizations (Goal 8), and grace-period Rent Alerts with navigation badge and monthly dismissal/reappearance (Goal 10).

### What you got
The assistant extended `GET /api/maintenance` with SQL `LIKE`, filters, whitelisted `FIELD()` sorting, and `LIMIT/OFFSET` pagination; created `backend/app/dashboard/routes.py` with role-scoped KPIs and 3 Chart.js datasets; added `/api/rent/alerts` and `/api/rent/alerts/dismiss` in `backend/app/rent/routes.py`; built `frontend/js/dashboard.js` and updated `dashboard.html`, `maintenance.js`, and `rent.js`; and added live MySQL integration tests in `backend/tests/test_session5_search_dashboard_alerts.py`.

### What you corrected
On the first run of `test_session5_search_dashboard_alerts.py`, `setUp` threw `RuntimeError: Working outside of application context` because `db_cursor()` accesses `current_app`, and `maintenance_history` also needed to be truncated between tests. Wrapped `setUp` in `with self.app.app_context():` and added `maintenance_history` to the `TRUNCATE` list; all 20 tests then passed.

## Session 6 — End-to-end QA, demo seeding, and deployment prep

### Prompt
Asked the assistant to start Session 6: run full QA and role-based security testing across all 10 goals (and 13 Section 9 scenarios), create realistic demo data seeding, finalize documentation (`architecture.md`, `SUBMISSION.md`), and prepare deployment configuration.

### What you got
The assistant built `backend/sql/seed_demo.py` (idempotent manager + 3 contractors + 6 active/1 archived units + multi-month rent + 6 requests across all lifecycle stages), `backend/tests/test_session6_e2e_security.py` (verifying all 13 QA/security scenarios against live MySQL), `backend/sql/init_db.py`, cloud SSL support in `db.py`/`config.py`, `frontend/js/config.js`, `docs/deployment.md`, and updated `SUBMISSION.md` and `docs/`.

### What you corrected
Held off adding `gunicorn` directly to `backend/requirements.txt` until user confirmation (per the project rule to explain any new library before introducing it) and documented it clearly in `docs/deployment.md` for Render production deployment.

## Home landing page & role portals

### Prompt
Asked the assistant to add a Home page introducing RentFlow with a brief description, a picture of a small residential building, and clear login/registration entry buttons for both Property Owners/Managers and Contractors.

### What you got
The assistant turned `frontend/index.html` into a responsive landing page with a custom vector building illustration (`frontend/assets/rentflow-building.svg`) and role-specific Owner/Manager & Contractor portal cards, moved the sign-in/bootstrap form to `frontend/login.html` with a role tab switcher, and updated redirects in `api.js` and `auth.js`.

### What you corrected
Image generation hit a server capacity 503 error, so the assistant built a clean crisp local SVG illustration (`rentflow-building.svg`) instead, and kept registration behind bootstrap + manager-only API rules so adding Owner/Contractor portal buttons never introduced an unauthenticated privilege escalation hole.

## Dedicated split-screen Owner & Contractor login portals

### Prompt
Provided screenshots showing the first `login.html` switcher looked awkward and `index.html` hero felt cramped, and asked for a cleaner "learn about the app first, then choose sign in / sign up" Home page plus unique login experiences for Owners/Managers and Contractors.

### What you got
The assistant decluttered `frontend/index.html` (spacious hero + features + dedicated portal cards section), and created two split-screen themed login portals (`frontend/owner-login.html` in royal blue and `frontend/contractor-login.html` in emerald/slate) with role-mismatch guards in `frontend/js/auth.js`.

### What you corrected
Replaced the single generic `login.html` white-box toggle (where both buttons had visually collided) with dedicated split-screen role portals and moved `login.html` to a clean redirect shim.

## Public Owner Sign Up & multi-owner workspace isolation

### Prompt
Pointed out that a single-owner setup prevents any new property owner from registering their own properties on RentFlow, and asked for a clean **Sign Up** button on the Home and Owner Login pages so new users can sign up and register their own units.

### What you got
Added `owner_id` workspace isolation across `backend/sql/schema.sql`, `auth`, `units`, `rent`, `maintenance`, `dashboard`, and `seed_demo.py`; enabled public `manager` Sign Up while keeping `contractor` creation manager-only; simplified `frontend/index.html` with Sign In / Sign Up CTAs and `frontend/owner-login.html` with a Sign In / Sign Up toggle; and added `test_multi_owner_signup_and_workspace_isolation` against live MySQL.

### What you corrected
Replaced the single-company `"Workspace already initialized"` block with a true multi-owner workspace boundary (`uq_units_owner_number`) so every new owner starts with an empty portfolio and cannot access another owner's units, payments, requests, or contractors.

## Final Visual Polish — Architectural Forest & Warm Cream Theme

### Prompt
Approved **Theme A — Architectural Forest & Warm Cream** (`#0F3D3E` forest green, `#FAF8F5` warm cream, Plus Jakarta Sans / DM Sans typography, custom RentFlow SVG logo & favicon, and subtle architectural dashboard polish) while keeping backend, dependencies, and all 10 core goals strictly unchanged.

### What you got
Added `frontend/assets/favicon.svg`, inline SVG RentFlow roofline emblems, rethemed `frontend/assets/rentflow-building.svg`, updated `frontend/css/styles.css` with Forest & Warm Cream tokens, blueprint-grid hero/auth banners, tabular-nums ledger figures, and top-accent KPI cards, and harmonized Chart.js colors in `frontend/js/dashboard.js`.

### What you corrected
Preserved all existing DOM IDs, Bootstrap structure, and JS bindings (`auth.js`, `units.js`, `rent.js`, `maintenance.js`) so the visual upgrade changed zero API contracts or dependencies.

## Cloud Deployment, README & Sidebar Navigation UX

### Prompt
Requested step-by-step cloud deployment across free tiers, a polished GitHub `README.md`, clickable sidebar Home logo navigation, and an option to collapse the sidebar on desktop for full-width workspace views.

### What you got
Configured `gunicorn` and `render.yaml`, initialized and seeded TiDB Cloud Serverless (`init_db.py` + `seed_demo.py`), deployed the API on Render and static UI on Vercel, updated `SUBMISSION.md` and `README.md` with live links, made the sidebar RentFlow emblem link to `index.html`, and added a smooth desktop/mobile `☰` sidebar collapse toggle in `dashboard.html`, `styles.css`, and `auth.js`.

### What you corrected
Advised against auto-hiding the sidebar on *every* desktop tab click (which forces extra clicks when switching tabs) in favor of an explicit top-bar collapse toggle (`sidebar-collapsed`), keeping 1-click navigation while giving full-screen width on demand.
