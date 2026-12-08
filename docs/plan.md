# Plan

Answer each of these, in your own words.

- **How did you break the work into sessions?**
  The project is split into 6 structured sessions targeting ~2 hours each (~12 hours total), plus a final deployment/verification buffer:
  - **Session 1 (3 Dec):** Assignment review, project scaffolding, Python `venv` & Flask config, MySQL schema design, initial `docs/`, and Git setup.
  - **Session 2 (4 Dec):** Auth & RBAC (`users`, bcrypt, JWT, manager/contractor decorators), login UI, and unit CRUD + archive/restore.
  - **Session 3 (5 Dec):** Monthly rent recording, full/underpaid/overpaid classification, transaction-safe bulk rent import, CSV rent roll export, and rent edge-case tests.
  - **Session 4 (6 Dec):** Maintenance requests (create, edit description/priority), lifecycle state machine, many-to-many contractor assignments, and immutable `maintenance_history`.
  - **Session 5 (7 Dec):** Server-side request search/filter/sort/pagination, dashboard KPIs & Chart.js charts, and grace-period rent alerts with monthly dismissal/reappearance.
  - **Session 6 (8 Dec):** Full-app & RBAC security testing across all 10 goals, demo seeding, documentation completion, GitHub push, and live deployment verification.

- **What order did you build in, and why that order?**
  1. **Foundation & Schema first (Session 1):** Getting foreign keys, unique constraints, and append-only triggers right upfront prevents costly migrations later.
  2. **Auth & Units second (Session 2):** Every subsequent feature depends on authenticated users, role enforcement, and existing units.
  3. **Rent & Bulk Processing third (Session 3):** Units and manager auth enable testing single/bulk payments and CSV export with real transactions.
  4. **Maintenance & Immutable History fourth (Session 4):** Builds the state machine, many-to-many contractor assignments, and append-only audit trail together so every action logs history from day one.
  5. **Search, Dashboard & Alerts fifth (Session 5):** Aggregation queries and server-side filtering are most meaningful once rent and maintenance data exist.
  6. **End-to-End QA & Deployment last (Session 6):** Verifies all 10 goals, security boundaries, and live hosting.

- **What did you estimate versus what it actually took?**
  - **Session 1:** Estimated ~2 hours. Actual duration: ~10 minutes of active setup/scaffolding/GitHub push (`21:41`–`21:47 IST` and `22:04`–`22:06 IST`).
  - **Session 2:** Estimated ~2 hours. Actual duration: ~20 minutes (`15:20`–`15:24 IST` coding/tests + `15:52`–`16:08 IST` local MySQL setup, `schema.sql` load, and live browser verification).
  - **Session 3:** Estimated ~2 hours. Actual duration: ~4 minutes (`16:39`–`16:43 IST`, verified with 13 unit/stub tests + live MySQL integration smoke check).
  - **Session 4:** Estimated ~2 hours. Actual duration: ~4 minutes (`13:27`–`13:31 IST`, verified with 17 unit/stub tests + live MySQL trigger and lifecycle smoke check).
  - **Session 5:** Estimated ~2 hours. Actual duration: ~7 minutes (`21:46`–`21:53 IST`, verified with 20 total tests including live MySQL integration suites for search/filter/pagination, dashboard KPIs/charts, and alert dismissal/reappearance).
  - **Session 6:** Estimated ~2 hours. Actual duration: ~5 minutes (`15:35`–`15:40 IST`, verified 23 tests including all 13 Section 9 QA/security scenarios + multi-owner isolation on live MySQL, `seed_demo.py`, `init_db.py`, deployment guide, and `SUBMISSION.md`), followed by live deployment on TiDB Cloud Serverless, Render, and Vercel plus final Architectural Forest & Warm Cream UI polish.

- **What did you cut when you ran short?**
  - Nothing cut from the 10 mandatory goals. All optional stretch ideas (tenant portal, photo attachments, contractor ratings, preventive schedules, late fees, utility billing, checklists) were excluded upfront to protect quality on the 10 core goals.
