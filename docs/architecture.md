# Architecture

Answer each of these, in your own words, once the system has taken real shape.

- **What are the moving pieces, and how do they talk to each other?**
  - **Browser Frontend (`frontend/`):** Static HTML5, CSS3, Bootstrap 5, Vanilla JavaScript (`fetch`), and Chart.js. `frontend/index.html` introduces RentFlow and links to dedicated Owner (`owner-login.html` with Sign In / Sign Up) and Contractor (`contractor-login.html`) portals; `frontend/js/config.js` resolves the API base URL, `api.js` injects `Authorization: Bearer <token>` headers, `auth.js` renders role-scoped navigation (Manager vs. Contractor), and modular scripts (`dashboard.js`, `units.js`, `rent.js`, `maintenance.js`) drive each view.
  - **Flask REST API (`backend/app/`):** Python Flask application organized into five blueprints: `auth`, `units`, `rent`, `maintenance`, and `dashboard`. It hashes passwords with `Flask-Bcrypt`, signs/validates JWTs via `Flask-JWT-Extended`, enforces server-side RBAC (`@role_required`) and per-owner `workspace_id` isolation (`owner_id`), executes lifecycle/rent/alert business rules, and queries MySQL through parameterized SQL in `backend/app/db.py`.
  - **MySQL Database (`backend/sql/schema.sql`):** Stores normalized relational data across `users`, `units`, `rent_payments`, `maintenance_requests`, `request_assignments`, `maintenance_history`, and `rent_alert_dismissals`, enforcing referential integrity, uniqueness constraints, and append-only triggers on `maintenance_history`.

- **Where does each piece run?**
  - **Local development:** Static frontend on `http://127.0.0.1:5500`, Flask API on `http://127.0.0.1:5001`, and local MySQL Community Server (`127.0.0.1:3306`).
  - **Production deployment:** Static frontend on Vercel (`https://rentflow-frontend-mocha.vercel.app`), Flask API + Gunicorn on Render (`https://rentflow-ud8j.onrender.com`), and managed TiDB Cloud Serverless MySQL connected over TLS via environment variables (`DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, `DB_NAME`, `JWT_SECRET_KEY`, `CORS_ORIGINS`).

- **What is the request path for one representative user action, end to end?**
  - *Moving a maintenance request to `Scheduled` (`PATCH /api/maintenance/<id>/status`):*
    1. In the browser detail modal, the user clicks **Move to Scheduled**; `frontend/js/maintenance.js` calls `apiRequest('/maintenance/<id>/status', { method: 'PATCH', body: { status: 'Scheduled', note } })`.
    2. `Flask-CORS` validates the origin, Flask routes to `transition_status` in `backend/app/maintenance/routes.py`, and `@role_required('manager', 'contractor')` verifies the JWT and reloads the active user from `users`.
    3. Inside a MySQL transaction (`db_cursor(commit=True)`), the handler loads the request, verifies contractor assignment if the caller is a contractor, and counts rows in `request_assignments` for `request_id`.
    4. `validate_status_transition()` in `backend/app/maintenance/service.py` checks `ALLOWED_TRANSITIONS['Triaged']` and verifies `assigned_contractor_count >= 1`; if zero, it returns `400 Bad Request` (`"Cannot move maintenance request to Scheduled without at least one assigned contractor"`).
    5. Otherwise, it updates `maintenance_requests.status = 'Scheduled'`, calls `append_history()` to insert an immutable `'status_changed'` row into `maintenance_history`, commits the transaction, and returns `200 OK` with the updated request and timeline so the UI refreshes both the table and timeline modal.

- **What did you decide *not* to build, and why?**
  - **Frontend frameworks (React/Vue/Angular) and Node.js:** Rejected to keep the stack simple, align with existing HTML/CSS/Vanilla JS/Bootstrap skills, and avoid build-pipeline overhead inside a ~12-hour budget.
  - **ORM (SQLAlchemy):** Rejected in favor of raw parameterized SQL via `mysql-connector-python` so transactions, joins, pagination counts, and constraints remain transparent and directly debuggable.
  - **Stretch features (tenant portal, photo uploads, late fees, utility billing, contractor ratings) and AI/ML features:** Deliberately excluded so the entire 12-hour budget goes into solidly implementing and testing all 10 mandatory goals.
