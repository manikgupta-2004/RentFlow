# Architecture

Answer each of these, in your own words, once the system has taken real shape.
*(Initial Session 1 baseline — to be updated as backend modules and frontend views are built in Sessions 2–6.)*

- **What are the moving pieces, and how do they talk to each other?**
  - **Browser Frontend (`frontend/`):** Static HTML5, CSS3, Bootstrap 5, Vanilla JavaScript (`fetch`), and Chart.js. It authenticates against the backend, stores the JWT access token, renders role-appropriate views (Manager vs. Contractor), and sends JSON requests with `Authorization: Bearer <token>` headers.
  - **Flask REST API (`backend/app/`):** Python Flask application organized into feature modules (`auth`, `units`, `rent`, `maintenance`, `dashboard`). It validates input, verifies JWTs via `Flask-JWT-Extended`, enforces server-side role-based access control, executes business rules (lifecycle transitions, rent classification, grace-period alerts), and talks to MySQL over parameterized SQL queries (`mysql-connector-python` connection pool in `backend/app/db.py`).
  - **MySQL Database (`backend/sql/schema.sql`):** Stores normalized relational data across `users`, `units`, `rent_payments`, `maintenance_requests`, `request_assignments`, `maintenance_history`, and `rent_alert_dismissals`, enforcing referential integrity, uniqueness constraints, and append-only triggers on `maintenance_history`.

- **Where does each piece run?**
  - **Local development:** The frontend runs from a local static file server (e.g., `http://127.0.0.1:5500` or `8000`), the Flask API runs locally on `http://127.0.0.1:5001`, and MySQL runs locally (`127.0.0.1:3306`).
  - **Planned production deployment:** Static frontend on Vercel (or equivalent free static host), Flask API on Render (or equivalent free Python host), and a free-tier managed MySQL database connected via environment variables (`DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, `DB_NAME`, `JWT_SECRET_KEY`).

- **What is the request path for one representative user action, end to end?**
  - *Example (planned for Session 4 — moving a maintenance request to `Scheduled`):*
    1. A property manager selects `Scheduled` on a maintenance request in the browser UI and clicks Save; `frontend/js/maintenance.js` sends `PATCH /api/maintenance/<id>/status` with `{ "status": "Scheduled" }` and the Bearer JWT.
    2. Flask-CORS validates the origin, Flask routes to the maintenance blueprint, and `@jwt_required()` + `@role_required('manager', 'contractor')` authenticate the user and verify access to that request.
    3. Inside a MySQL transaction (`db_cursor(commit=True)`), the backend queries the current request row and counts rows in `request_assignments` for `request_id`.
    4. If `assigned_count == 0`, the backend rolls back and returns `400 Bad Request` with `"Cannot schedule a maintenance request without at least one assigned contractor"`.
    5. Otherwise, it updates `maintenance_requests.status = 'Scheduled'`, inserts an immutable audit row into `maintenance_history` (`event_type = 'status_changed'`, old/new status, `actor_id`), commits the transaction, and returns `200 OK` with the updated request and timeline.
    *(Session 1 currently implements `/api/health` in `backend/app/__init__.py` as the verified end-to-end health probe.)*

- **What did you decide *not* to build, and why?**
  - **Frontend frameworks (React/Vue/Angular) and Node.js:** Rejected to keep the stack simple, align with existing HTML/CSS/Vanilla JS/Bootstrap skills, and avoid build-pipeline overhead inside a ~12-hour budget.
  - **ORM (SQLAlchemy):** Rejected in favor of raw parameterized SQL via `mysql-connector-python` so transactions, joins, pagination counts, and constraints remain transparent and directly debuggable.
  - **Stretch features (tenant portal, photo uploads, late fees, utility billing, contractor ratings) and AI/ML features:** Deliberately excluded so the entire 12-hour budget goes into solidly implementing and testing all 10 mandatory goals.
