# Medelex — Pharmacy Demand Forecasting & Inventory System

Monorepo containing:
- `ml/` — `medelex_ml` v0.2 forecasting, FEFO allocation, expiry alerts, and reorder optimization package.
- `backend/` — FastAPI + SQLAlchemy + JWT + APScheduler API server (SQLite out-of-the-box, MySQL 8 compatible via `backend/schema.sql` & `.env`), also serving the built React UI in single-service deployments.
- `frontend/` — React + Vite + Chart.js pharmacy dashboard & counter POS UI (connects live to FastAPI, with an offline mock mode toggle on login).

## Cloud Deployment (Non-Localhost Public URL)

### Option 1: Single-URL Deploy on Render (Frontend + Backend + ML + Swagger)
1. Push this repository to GitHub.
2. In [Render](https://render.com), click **New → Blueprint** and select your GitHub repository (`render.yaml` + `Dockerfile` are preconfigured).
3. Render builds both the React frontend and FastAPI+ML backend into one live HTTPS URL:
   - App UI: `https://<your-service>.onrender.com`
   - Swagger API Docs: `https://<your-service>.onrender.com/docs`

### Option 2: Split Deploy (Vercel Frontend + Render Backend)
- Deploy `backend/` + `ml/` via `render.yaml` (or Docker), then deploy `frontend/` to Vercel (`vercel.json` included) with environment variable `VITE_API_URL=https://<your-backend>.onrender.com`.

## Default Demo Accounts
- **Owner:** `owner` / `owner123` (full access, including accepting/dismissing reorder recommendations & creating users)
- **Staff:** `staff` / `staff123` (counter sales, stock-in, inventory, expiry alerts, forecasts)

## Local Development (Optional)
```powershell
.\start.ps1
```
- Backend Swagger UI: `http://127.0.0.1:8000/docs`
- Frontend UI: `http://localhost:5173`

## Running Tests
```powershell
# ML package tests (18 tests)
cd ml
..\.venv\Scripts\python.exe -m pytest -q tests

# Backend API tests (6 tests)
cd ..\backend
..\.venv\Scripts\python.exe -m pytest -v tests
```
