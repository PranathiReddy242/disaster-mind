# Disaster Mind — AI-Powered Disaster Response & Resource Allocation System

> **Core philosophy:** *Advanced intelligence. Understandable decisions. Practical execution.*

Disaster Mind is a full-stack emergency decision-support platform developed for the Department of CSE (Artificial Intelligence and Data Science). It combines real PostgreSQL persistence (Neon PostgreSQL 17 + PostGIS + Row-Level Security), FastAPI RBAC backend, hybrid NLP extraction, explainable Scikit-learn severity estimation, TF-IDF + geospatial duplicate detection, OSRM/OpenStreetMap routing, and Mixed-Integer Linear Programming (SciPy HiGHS MILP) resource optimization inside an accessible bilingual (**English & Telugu**) React interface.

## Repository Structure

```
disaster-mind/
├── frontend/          # React 18 + TypeScript + Vite + Tailwind + Leaflet + Recharts + Vitest
├── backend/           # FastAPI + Pydantic v2 + SQLAlchemy 2 + Alembic + Auth/RBAC + Services
├── ml/                # Synthetic severity training pipeline, datasets, and versioned artifacts
├── database/          # PostGIS triggers, Row-Level Security (RLS) policies, least-privilege grants
├── tests/             # Unit, mathematical optimization, and full 18-step PostgreSQL E2E tests
├── docs/              # Architecture, ER diagram, API contracts, ML & optimization docs, deployment
├── scripts/           # Repeatable non-destructive demo seeder (scripts/seed_demo.py)
├── render.yaml        # Free-tier Render backend deployment blueprint
└── .env.example       # Safe environment variable template
```

## Quick Start (Local Development)

### 1. Environment Setup
Copy `.env.example` to `backend/.env` and `frontend/.env`, filling in your Neon/Supabase PostgreSQL credentials and generated `JWT_SECRET_KEY`.

### 2. Backend & Database Migrations
```bash
cd backend
python -m pip install -r requirements.txt
python -m alembic upgrade head
cd ..
python ml/train_severity_model.py
python scripts/seed_demo.py
cd backend
uvicorn app.main:app --reload --port 8000
```

### 3. Frontend
```bash
cd frontend
npm install
npm run dev
```

## Demo Accounts (Authenticated Real Accounts)
- **Citizen:** `citizen.demo@disastermind.org` / `DemoCitizen#2026!`
- **Responder:** `responder.demo@disastermind.org` / `DemoResponder#2026!`
- **Administrator:** `admin.demo@disastermind.org` / `DemoAdmin#2026!`

> All demo incidents, facilities, and supply quantities are explicitly flagged (`data_origin='demo'`, `is_simulated=True`) and strictly separated from live user-submitted records.

## Running Tests & Quality Checks
- **Backend & PostgreSQL E2E Tests:** `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -m pytest tests -v`
- **Frontend Tests:** `cd frontend && npm test`
- **Frontend Lint & Build:** `cd frontend && npm run lint && npm run build`

## Operational & Safety Disclaimer
Disaster Mind is an academic engineering decision-support platform designed to assist human coordinators. It does not autonomously dispatch emergency services and is not certified for unassisted real-world emergency operations without independent validation.
