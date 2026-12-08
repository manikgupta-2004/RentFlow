# RentFlow — Property Rental & Maintenance Management

**RentFlow** is a full-stack property rental and maintenance management platform that replaces scattered spreadsheets, paper notebooks, and sticky notes with a single, role-scoped workspace for Property Owners/Managers and Maintenance Contractors.

- **Live Application:** https://rentflow-frontend-mocha.vercel.app
- **Backend API Health:** https://rentflow-ud8j.onrender.com/api/health
- **Submission Summary:** [SUBMISSION.md](SUBMISSION.md)

---

## Live Demo Accounts

Any new Property Owner can click **Sign Up** on the Home page to register and manage their own isolated portfolio, or sign in with the seeded demo accounts below:

| Role | Email | Password | Portal |
|------|-------|----------|--------|
| Property Owner / Manager | `manager@rentflow.demo` | `Manager@123` | Owner Login |
| Maintenance Contractor 1 | `ramesh@rentflow.demo` | `Contractor@123` | Contractor Login |
| Maintenance Contractor 2 | `suresh@rentflow.demo` | `Contractor@123` | Contractor Login |
| Maintenance Contractor 3 | `anita@rentflow.demo` | `Contractor@123` | Contractor Login |

> **Note on free-tier hosting:** The backend runs on Render's free plan and may take ~30–50 seconds to wake up on the first request after ~15 minutes of inactivity.

---

## Core Features

1. **Multi-Owner Workspaces & Server-Side RBAC**
   - Public **Owner Sign Up** creates an isolated workspace (`owner_id`) per property owner so portfolios, contractors, payments, and alerts remain strictly separated.
   - Contractors are created by their Property Manager inside the dashboard and can only view/update maintenance requests assigned to them—unit financials, rent logs, CSV exports, and other owners' data are blocked on the server (`403` / `404`).

2. **Units & Portfolio Archiving**
   - Create, edit, search, archive, and restore rental units (`unit_number` unique per owner via `uq_units_owner_number`).
   - Archiving hides a unit from default active lists while preserving historical rent payments and maintenance timelines.

3. **Rent Tracking, Atomic Bulk Import & CSV Export**
   - Record monthly rent payments normalized by billing month (`YYYY-MM-01`), automatically classified as `matched`, `underpaid`, or `overpaid`.
   - Transaction-safe bulk rent batch upload (`POST /api/rent/bulk`) classifying valid rows, flagging `unmatched`, `duplicate`, and `invalid` rows in a per-unit report, and rolling back atomically on DB errors.
   - Formula-injection-safe CSV rent roll export (`GET /api/rent/export-csv`).

4. **Maintenance Lifecycle & Contractor Assignments**
   - Enforced workflow transitions: `Reported -> Triaged -> Scheduled -> Resolved`, plus reopening `Resolved -> Triaged`.
   - Many-to-many contractor assignments (`request_assignments`); scheduling (`Scheduled`) requires at least one assigned contractor.
   - Server-side description search (`LIKE`), filters (`unit_id`, `status`, `priority`, `contractor_id`), whitelisted sorting, and `LIMIT/OFFSET` pagination.

5. **Immutable Audit History (`maintenance_history`)**
   - Every creation, edit, status change, contractor assignment/unassignment, and work note is logged permanently.
   - Protected against edits and deletions at both the Flask API (`403 Forbidden`) and MySQL level (`BEFORE UPDATE` / `BEFORE DELETE` triggers in [backend/sql/schema.sql](backend/sql/schema.sql)).

6. **Grace-Period Overdue Rent Alerts & Live Dashboard**
   - Flags unpaid/underpaid active units once the monthly grace period (`5` days) passes, with a live sidebar badge count.
   - Month-specific alert dismissals (`rent_alert_dismissals`) clear the alert for the current month and automatically resurface it in future months if still unpaid.
   - Live KPIs and Chart.js visualizations (by status, by contractor, and resolved per week over the last 8 weeks).

---

## Tech Stack

| Layer | Technology |
|-------|------------|
| **Frontend** | HTML5, CSS3, Bootstrap 5, Vanilla JavaScript (`fetch`), Chart.js |
| **Backend** | Python 3, Flask, Gunicorn, Flask-JWT-Extended, Flask-Bcrypt, Flask-CORS |
| **Database** | MySQL 8.0+ / TiDB Cloud Serverless (`mysql-connector-python`, raw parameterized SQL) |
| **Hosting** | Vercel (Frontend), Render (Backend API), TiDB Cloud Serverless (Managed MySQL) |

---

## Project Structure

```text
RentFlow/
├── backend/
│   ├── app/
│   │   ├── auth/          # Sign up, login, JWT auth decorators, contractor listing
│   │   ├── units/         # Owner-scoped unit CRUD, archive, and restore
│   │   ├── rent/          # Single & bulk rent recording, CSV export, grace-period alerts
│   │   ├── maintenance/   # Lifecycle rules, assignments, search/pagination, audit history
│   │   ├── dashboard/     # Manager & contractor KPIs and Chart.js datasets
│   │   ├── config.py      # Environment & SSL/CORS configuration
│   │   └── db.py          # Pooled MySQL connection & transaction context manager
│   ├── sql/
│   │   ├── schema.sql     # Relational DDL + immutability triggers
│   │   ├── init_db.py     # Idempotent schema initializer for local/cloud MySQL
│   │   └── seed_demo.py   # Idempotent demo data seeder (manager, contractors, units, rent, repairs)
│   ├── tests/             # 23 unit, RBAC, transaction, and live-MySQL E2E tests
│   ├── requirements.txt
│   └── run.py
├── frontend/
│   ├── index.html             # Public RentFlow landing page
│   ├── owner-login.html       # Split-screen Owner Sign In / Sign Up portal
│   ├── contractor-login.html  # Split-screen Contractor Sign In portal
│   ├── dashboard.html         # Single-page role-scoped workspace shell
│   ├── assets/                # Custom SVG building illustration
│   ├── css/styles.css
│   └── js/                    # config.js, api.js, auth.js, dashboard.js, units.js, rent.js, maintenance.js
├── docs/
│   ├── architecture.md
│   ├── schema.md
│   ├── decisions.md
│   ├── plan.md
│   ├── ai-prompts.md
│   ├── work-log.md
│   └── deployment.md
├── render.yaml
└── SUBMISSION.md
```

---

## Local Development & Testing

### 1. Backend & Database Setup

```bash
python3 -m venv venv
./venv/bin/pip install -r backend/requirements.txt

cp backend/.env.example backend/.env
# Edit backend/.env with your local MySQL credentials and a strong JWT_SECRET_KEY

./venv/bin/python backend/sql/init_db.py
./venv/bin/python backend/sql/seed_demo.py

cd backend && ../venv/bin/python run.py
# API listens on http://127.0.0.1:5001
```

### 2. Frontend Server

```bash
cd frontend && ../venv/bin/python -m http.server 5500 --bind 127.0.0.1
# Open http://127.0.0.1:5500/index.html
```

### 3. Run the Automated Test Suite

```bash
./venv/bin/python -m unittest discover -s backend/tests -v
```

Covers **23 automated tests** across auth/RBAC, unit CRUD/archiving, bulk rent transaction rollback & CSV escaping, maintenance state machine & immutable history triggers, server-side search/filter/pagination, dashboard KPI isolation, rent alert rollover, and live-MySQL multi-owner workspace isolation.

---

## Documentation

- [Submission Summary](SUBMISSION.md)
- [System Architecture](docs/architecture.md)
- [Database Schema](docs/schema.md)
- [Key Engineering Decisions](docs/decisions.md)
- [Development Plan](docs/plan.md)
- [AI Prompts Log](docs/ai-prompts.md)
- [Work Log](docs/work-log.md)
- [Free-Tier Deployment Guide](docs/deployment.md)
