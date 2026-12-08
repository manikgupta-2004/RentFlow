# Free-Tier Deployment Guide

## Recommended Free-Tier Architecture
1. **Managed MySQL Database:** Aiven for MySQL (Free Tier) or TiDB Cloud Serverless.
2. **Backend (Flask REST API):** Render (Free Web Service).
3. **Frontend (Static HTML/CSS/JS):** Vercel (Hobby Free Tier) or Netlify.

## Step 1 — Create & Initialize Managed MySQL
1. Provision a free MySQL database and copy its `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, `DB_NAME`, and CA certificate (`DB_SSL_CA_PEM`) if TLS is required.
2. Point `backend/.env` (or export those variables in your shell) at the cloud database and run:
   ```bash
   ./venv/bin/python backend/sql/init_db.py
   ./venv/bin/python backend/sql/seed_demo.py
   ```
   *(Note: Some managed MySQL providers restrict `CREATE TRIGGER` without `LOG_BIN_TRUST_FUNCTION_CREATORS=1`; `init_db.py` handles this gracefully while API-layer `403` immutability guards remain active.)*

## Step 2 — Deploy Flask Backend on Render
1. Create a **New Blueprint** (uses `render.yaml`) or **New Web Service** connected to `https://github.com/manikgupta-2004/RentFlow`.
2. **Root Directory:** `backend`
3. **Build Command:** `pip install -r requirements.txt` *(includes `gunicorn==27.0.1`)*
4. **Start Command:** `python sql/init_db.py && python sql/seed_demo.py && gunicorn run:app --bind 0.0.0.0:$PORT` *(automatically initializes tables and seeds demo data safely on first boot)*
5. **Environment Variables:**
   - `FLASK_ENV=production`
   - `JWT_SECRET_KEY=<long random secret>`
   - `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, `DB_NAME`
   - `DB_SSL_CA_PEM` (if required by your MySQL host)
   - `CORS_ORIGINS=https://<your-vercel-app>.vercel.app`
   - `RENT_GRACE_PERIOD_DAYS=5`
6. Verify `https://<your-render-service>.onrender.com/api/health` returns `{"status": "ok", "database": "ok", ...}`.

## Step 3 — Deploy Frontend on Vercel
1. Set `PRODUCTION_API_BASE` in `frontend/js/config.js` to `https://<your-render-service>.onrender.com/api` and push to `main`.
2. Import the repository in Vercel with **Root Directory** set to `frontend` and **Framework Preset** set to `Other` (no build command needed).
3. Verify login using the demo credentials in `SUBMISSION.md`, and update `SUBMISSION.md` with the final live URL before submitting.
