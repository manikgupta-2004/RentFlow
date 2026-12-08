# Decisions

Log the decisions that actually shaped this codebase — the ones where a real alternative existed and
you picked one. At least five entries. For each: what you chose, what you rejected, and why. At least
one entry must be a decision you later reversed — say what changed your mind. It can be any entry
below, not necessarily the last one; add a **Later reversed:** line to whichever one it is.

## Decision 1 — Raw parameterized SQL with `mysql-connector-python` instead of an ORM

- **Chose:** Raw SQL executed via `mysql-connector-python` with a pooled connection helper (`backend/app/db.py`) and explicit transactions.
- **Rejected:** SQLAlchemy / Flask-SQLAlchemy ORM.
- **Why:** Direct MySQL SQL matches existing familiarity, keeps multi-step transactions (bulk rent processing and maintenance status + history writes) completely explicit, and makes server-side filtering/sorting/pagination queries straightforward to inspect and tune.

## Decision 2 — Append-only `maintenance_history` protected at both API and database levels

- **Chose:** No `PUT`/`PATCH`/`DELETE` endpoints for history entries, paired with MySQL `BEFORE UPDATE` and `BEFORE DELETE` triggers (`SIGNAL SQLSTATE '45000'`) in `backend/sql/schema.sql`.
- **Rejected:** Relying solely on omitting update/delete API routes without database-level protection.
- **Why:** Goal 9 requires an uneditable, non-deletable timeline even for property managers. Adding DB triggers protects audit integrity against accidental code changes or direct SQL mistakes, while keeping an easy-to-audit single source of truth in `schema.sql`.

## Decision 3 — Snapshotting `expected_rent` and `classification` on `rent_payments`

- **Chose:** Storing `expected_rent` and `classification` (`matched`, `underpaid`, `overpaid`) on each `rent_payments` row alongside `UNIQUE (unit_id, billing_month)`.
- **Rejected:** Computing payment status dynamically against `units.monthly_rent` at read time, or allowing multiple ungrouped payment rows per unit-month without a uniqueness check.
- **Why:** If a unit's rent changes later, historical months must keep the expected rent and classification from when the payment was recorded. A unique constraint per `(unit_id, billing_month)` also enforces Goal 7's duplicate-month handling reliably inside MySQL transactions.

## Decision 4 — Denormalising `resolved_at` on `maintenance_requests`

- **Chose:** Keeping a nullable `resolved_at` timestamp column on `maintenance_requests` (populated on transition to `Resolved`, cleared on reopen to `Triaged`).
- **Rejected:** Querying `maintenance_history` with subqueries every time the dashboard calculates "resolved this week" or the 8-week resolution chart.
- **Why:** `resolved_at` lets Goal 8 dashboard queries run with a direct indexed range scan on `maintenance_requests` while `maintenance_history` still keeps the full historical record of every resolution and reopen event.

## Decision 5 — Bootstrap-only open registration plus manager-only user creation

- **Chose:** Allowing unauthenticated `POST /api/auth/register` only when `users` is empty (and requiring the first user to be `manager`), then restricting subsequent account creation to authenticated `manager` accounts.
- **Rejected:** Leaving `POST /api/auth/register` publicly open for any role, or requiring manual SQL inserts before first login.
- **Why:** Open registration for `manager` accounts would allow any visitor to escalate privileges, while locking registration behind an existing manager would create a chicken-and-egg setup problem on fresh deployments. Checking `SELECT COUNT(*) FROM users` solves first-time setup safely without exposing a permanent backdoor.
- **Later reversed:** Because a deployed property management platform is unusable for new property owners if registration stops after the first account, added `owner_id` multi-owner workspace scoping across `users`, `units`, and all downstream queries (`rent`, `maintenance`, `dashboard`, `alerts`), opened public **Sign Up** for `manager` accounts (`owner_id = self.id`), and kept `contractor` creation restricted to authenticated managers (so each owner manages an isolated portfolio and team, verified in `test_multi_owner_signup_and_workspace_isolation`).

## Decision 6 — Bulk rent processing skips invalid/unmatched/duplicate rows while committing valid rows in one transaction

- **Chose:** Inside a single MySQL transaction, validating each row of `POST /api/rent/bulk`, recording valid non-duplicate active-unit rows (`matched`/`underpaid`/`overpaid`), reporting `unmatched`/`duplicate`/`invalid` rows in the per-unit report without crashing the batch, and rolling back the entire transaction if any unexpected DB error occurs.
- **Rejected:** Aborting the entire batch whenever a single unit identifier is unknown (`unmatched`) or duplicated.
- **Why:** Goal 7 explicitly requires returning a per-unit report classifying `matched`, `underpaid`, `overpaid`, and `unmatched` rows from a batch. Skipping unrecordable rows while keeping database writes inside one atomic transaction satisfies the per-row report requirement without leaving partial state on database errors.

## Decision 7 — Separate `/api/maintenance/unit-options` endpoint and `Scheduled` unassignment invariant

- **Chose:** Providing `GET /api/maintenance/unit-options` (returning only `id`, `unit_number`, `address` for active units) for request creation, and blocking unassigning the last contractor while a request's status is `Scheduled`.
- **Rejected:** Reusing `/api/units` for contractors (which exposes `monthly_rent` and `tenant_name`), or allowing a `Scheduled` request to lose its only contractor without reopening/reassigning.
- **Why:** Goal 1 forbids contractors from seeing any rent data, while Goal 3 allows contractors to create maintenance requests. A dedicated minimal projection satisfies both without leaking rent figures, and guarding the last contractor on `Scheduled` keeps Goal 4's scheduling invariant true at all times.

## Decision 8 — Currency formatting in the frontend UI

- **Chose:** Initially configured `formatCurrency()` in `frontend/js/api.js` and modal labels (`dashboard.html`) with `en-US` / `USD` (`$`) as a generic SaaS default.
- **Rejected:** Hardcoding plain numbers without currency formatting.
- **Why:** Standardized formatting improves readability across KPIs and rent tables.
- **Later reversed:** After testing the live UI with local property rents (`Apt 101`, `Apt 102` in Janakpuri), switched `formatCurrency()` to `en-IN` / `INR` (`₹`) and updated all labels in commit `d008740` to match Indian Rupee rent amounts.

## Decision 9 — Month-scoped `rent_alert_dismissals` and testing-only `as_of` date override

- **Chose:** Recording alert dismissals as `(unit_id, billing_month)` pairs in `rent_alert_dismissals` and allowing an optional `?as_of=YYYY-MM-DD` date parameter only when `app.config["TESTING"]` is enabled.
- **Rejected:** Adding a boolean `alert_dismissed` column on `units`, or keeping date overrides enabled in production.
- **Why:** A boolean on `units` would permanently suppress alerts in future months (violating Goal 10), whereas keying dismissals by `(unit_id, billing_month)` automatically causes alerts to reappear after the grace period in later months. Restricting `as_of` behind `TESTING` lets integration tests verify month rollovers deterministically without exposing date spoofing in production.

## Decision 10 — Python schema initializer (`init_db.py`) and bcrypt demo seeder (`seed_demo.py`)

- **Chose:** Writing `backend/sql/init_db.py` and `backend/sql/seed_demo.py` in Python using `mysql-connector-python` and `Flask-Bcrypt` rather than relying solely on raw SQL files with hardcoded password hashes.
- **Rejected:** Hardcoding bcrypt hashes in a static `seed.sql` file and requiring the `mysql` CLI binary to bootstrap cloud databases.
- **Why:** Managed free-tier MySQL hosts often require TLS (`DB_SSL_CA_PEM`), use provider-assigned database names (like `defaultdb`), or restrict `CREATE DATABASE`/`CREATE TRIGGER` privileges. Python scripts run identically locally and from Render/CI with real bcrypt hashes and graceful trigger handling.
