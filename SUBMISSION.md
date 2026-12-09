# Submission

Fill this in and commit it. This is the first file we open.

## Links

- **GitHub repository:** https://github.com/manikgupta-2004/RentFlow
- **Live application:** https://rentflow-frontend-mocha.vercel.app
- **Backend API:** https://rentflow-ud8j.onrender.com/api/health

## Notes for the reviewer

- A full step-by-step walkthrough with copy-paste examples (adding units, contractors, bulk rent rows, maintenance requests, and alerts) is included in [README.md](README.md#how-to-use-rentflow-step-by-step-guide-with-examples).
- Demo data can be seeded into any clean MySQL database via `python backend/sql/init_db.py && python backend/sql/seed_demo.py`.
- If hosted on Render's free tier, the backend sleeps when idle and the first request can take 30–60 seconds to wake.

## Demo credentials

| Role | Email | Password |
|------|-------|----------|
| Property Manager | `manager@rentflow.demo` | `Manager@123` |
| Maintenance Contractor 1 | `ramesh@rentflow.demo` | `Contractor@123` |
| Maintenance Contractor 2 | `suresh@rentflow.demo` | `Contractor@123` |
| Maintenance Contractor 3 | `anita@rentflow.demo` | `Contractor@123` |

## Stack

| Layer | What you used | Why |
|-------|---------------|-----|
| Frontend | HTML5, CSS3, Bootstrap 5, Vanilla JS, Chart.js | Matches existing frontend fluency with zero build-tool overhead and fast responsive SaaS UI delivery. |
| Backend | Python, Flask, Gunicorn, Flask-JWT-Extended, Flask-Bcrypt, Flask-CORS | Clean modular REST APIs with explicit server-side RBAC decorators, Gunicorn WSGI serving, and transparent request handling. |
| Database | MySQL / TiDB Cloud Serverless (`mysql-connector-python` raw parameterized SQL) | Relational integrity (FKs, unique constraints, append-only triggers) with explicit transaction control. |
| Hosting | Vercel (frontend) + Render (Flask + Gunicorn) + TiDB Cloud Serverless (MySQL) | Free-tier cloud split verified end-to-end (`https://rentflow-frontend-mocha.vercel.app` -> `https://rentflow-ud8j.onrender.com`). |

## Goal checklist

Mark each honestly. Partial is fine — say what is partial.

| # | Goal | Status | Notes |
|---|------|--------|-------|
| 1 | Accounts and roles | Done | Public Owner Sign Up + isolated per-owner `owner_id` workspaces, email/password login, bcrypt hashing, JWT auth, and server-side Manager & Contractor RBAC verified. |
| 2 | Units | Done | Create, edit, archive, restore, 1st-of-month rent due, configurable 5-day grace period, history retained on archive. |
| 3 | Maintenance requests | Done | Create & edit description/priority (role-scoped); rent-free unit options for contractors; unit detail shows requests. |
| 4 | Maintenance lifecycle | Done | `Reported -> Triaged -> Scheduled -> Resolved` + reopen to `Triaged`; contractor required for `Scheduled`; invalid moves rejected with clear errors. |
| 5 | Contractor assignments | Done | Many-to-many `request_assignments`; manager-only assign/unassign; contractors see only assigned requests across units. |
| 6 | Request search and filtering | Done | Server-side SQL `LIKE` search, unit/status/priority/contractor filters, whitelisted `FIELD()`/date sorting, `LIMIT/OFFSET` pagination, and total count. |
| 7 | Bulk rent and CSV | Done | Transaction-safe bulk payment processing (`matched`, `underpaid`, `overpaid`, `unmatched`, `duplicate`, `invalid`) and formula-safe CSV rent roll export. |
| 8 | Dashboard | Done | Real MySQL KPIs and 3 Chart.js charts (status, contractor, resolved per week for last 8 weeks), with rent metrics hidden from contractors. |
| 9 | Immutable history | Done | Append-only `maintenance_history` enforced via API (`403` on `PUT`/`PATCH`/`DELETE`) and MySQL `BEFORE UPDATE`/`BEFORE DELETE` triggers. |
| 10 | Rent alerts | Done | Grace-period overdue/underpaid alerts, sidebar badge count, month-specific dismissal (`rent_alert_dismissals`), and next-month reappearance. |

## How much time did you actually spend?

Approximately **51 minutes** across the 6 initial core build sessions (versus the 12-hour pacing budget), plus follow-up sessions for multi-owner workspace isolation, public Owner Sign Up, Architectural Forest & Warm Cream UI polish, and live deployment verification on TiDB Cloud, Render, and Vercel—all documented session by session in `docs/work-log.md`.

## What would you do next, with another 12 hours?

1. Add automated browser E2E tests (Playwright/Puppeteer) alongside the 23 backend API/MySQL tests.
2. Add refresh-token rotation and an audit log export for rent payment edits/adjustments.
3. **Automated Tenant Overdue Rent Reminders (V2):** Add `tenant_email` and `tenant_phone` columns on `units` (migrated ahead of backend rollout), an idempotent `rent_reminder_logs` table keyed by `(unit_id, billing_month, channel)` to prevent duplicate notifications, owner-scoped `Reply-To` SMTP email reminders triggered daily by an external cron job (avoiding Render free-tier sleep gaps), and 1-click WhatsApp deep-links (`wa.me`) as a zero-cost alternative to DLT-registered paid SMS, alongside photo attachments on maintenance requests.
4. **Online Tenant Portal & Issue Notifications (V2):** Add an owner-provisioned `tenant` role linked strictly to `units.id` (`unit_id`) so residents can log in, raise repair complaints for their own apartment, and track live status (`Reported -> Triaged -> Scheduled -> Resolved`), triggering instant email/WhatsApp notifications to the Property Owner upon submission and to the assigned Contractor upon assignment.

## What are you least happy with in this codebase, and why?

1. Sessions 2–4 unit tests rely on in-memory `FakeCursor` stubs (while Sessions 5–6 run full live MySQL integration tests); unifying all test suites onto live MySQL fixtures would remove stub maintenance overhead.
2. Description search uses SQL `LIKE '%term%'` for substring matching, which works well at portfolio scale (dozens of units) but would need a `FULLTEXT` index at 100x scale.
