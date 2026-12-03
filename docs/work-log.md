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
