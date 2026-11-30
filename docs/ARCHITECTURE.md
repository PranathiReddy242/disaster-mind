# Disaster Mind — System Architecture & Verified Free-Tier Stack

## 1. Core Philosophy
**Advanced intelligence. Understandable decisions. Practical execution.**
Disaster Mind is an integrated decision-support platform for emergency management. It supports human decision-making across citizens, responders, and administrators without autonomously executing critical operational actions.

## 2. Verified Free-Tier Technology Choices & Fallbacks
Every external dependency and hosting service was verified for current free-tier availability, limits, and terms before implementation:

| Layer | Selected Service / Library | Verified Free-Tier Limits & Terms | Fallback / Mitigation |
|---|---|---|---|
| **Database** | **Neon PostgreSQL 17 + PostGIS 3.5.7 + Native RLS** *(documented alternative to Supabase PostgreSQL because Neon is provisioned and verified in this environment)* | 1 GB storage/project, 100 CU-hours/month, 5-min scale-to-zero cold start, PostGIS & RLS supported natively. | Provider-agnostic SQLAlchemy + Alembic migrations; works identically on Supabase PostgreSQL with `DATABASE_URL` swap. |
| **Authentication** | **FastAPI JWT + bcrypt + DB-backed Sessions & Password Recovery + PostgreSQL RLS** | Self-hosted in FastAPI + Neon PostgreSQL (`profiles`, `auth_sessions`, `password_reset_tokens`). Zero external auth quota limits. | Optional `SUPABASE_JWT_SECRET` / OIDC verifier hook supported cleanly via `core/security.py`. |
| **File Storage** | **Local validated upload store** (`/uploads` with magic-byte & size validation) + DB metadata (`incident_attachments`) | 5 MB per image (JPEG/PNG/WEBP), magic-byte verified, randomized UUID filenames. | Note: Render free tier disks are ephemeral across restarts; architecture supports swapping to S3-compatible/Supabase Storage bucket via storage adapter. |
| **Frontend Hosting** | **Vercel (Hobby Tier)** | 100 GB bandwidth/mo, 1M CDN requests/mo, non-commercial personal/academic projects only. | Static Vite SPA build (`frontend/dist`) can be hosted on any static CDN (Cloudflare Pages, Render Static Sites, Netlify). |
| **Backend Hosting** | **Render (Free Web Service)** *(Blueprint `render.yaml`)* | 750 instance hrs/mo, 512 MB RAM, 0.1–0.5 CPU, spins down after 15 min inactivity (30–60s cold start), ephemeral filesystem. | Dockerized FastAPI (`backend/Dockerfile`) portable to Railway, Fly.io, or local/university server. |
| **NLP Engine** | **spaCy (`en_core_web_sm` / blank `en` pipeline) + Structured Rule/Pattern Extractor** | 100% local, zero external API calls, deterministic extraction + confidence & uncertainty flags. | Graceful degradation to regex/lexicon structured parser if spaCy statistical model is absent. |
| **ML Severity Engine** | **Scikit-learn (RandomForest / LogisticRegression / GradientBoosting calibrated ensemble)** | Runs locally in-process from versioned serialized artifacts (`ml/artifacts/`). Trained on clearly labeled **SYNTHETIC** disaster dataset with held-out evaluation. | Transparent rule-based severity scorer fallback if model artifact is missing or inputs are incomplete. |
| **Duplicate Detection** | **Scikit-learn TF-IDF + Cosine Similarity + Haversine Distance + Time-Window + Category Match** | Local computation in Python; administrator review & approval required before merging. | Exact category + spatial-window fallback if text description is minimal. |
| **Optimization Engine** | **Google OR-Tools (`pywraplp` MILP/LP) + SciPy `linprog` fallback** | Local deterministic mathematical solver comparing 4 strategies (FCFS, Population-Based, Severity-Only, Proposed Multi-Factor). | SciPy HiGHS LP solver if OR-Tools solver fails; requires admin approval before DB inventory transaction commits. |
| **Geospatial & Routing** | **Leaflet + OpenStreetMap + OSRM Public Demo + Nominatim + Shapely + PostGIS** | OSRM & Nominatim tested HTTP 200. Nominatim requires max 1 req/sec & custom `User-Agent`; ODbL attribution required. | Cached route/geocode DB records + Haversine & road-accessibility-weighted fallback distance/ETA if OSRM/Nominatim is unavailable. |
| **External Feeds** | **USGS Earthquake GeoJSON + GDACS Alert API** | Verified HTTP 200, unauthenticated public feeds. | Cached `external_data_sources` snapshots in PostgreSQL; core reporting & optimization remain 100% functional if feeds fail. |

## 3. Modular Separation
```
┌─────────────────────────────────────────────────────────────────────────┐
│ Frontend (React + TypeScript + Vite + Tailwind + Leaflet + i18n EN/TE) │
└───────────────────────────────┬─────────────────────────────────────────┘
                                │ HTTPS + Bearer JWT (CORS + Rate Limited)
┌───────────────────────────────▼─────────────────────────────────────────┐
│ Backend API (FastAPI + Pydantic v2 + SlowAPI)                           │
│  ├── Auth & RBAC Middleware (Citizen / Responder / Admin)               │
│  ├── Incident Reporting & Verification Workflow                         │
│  ├── NLP Extraction Engine (spaCy + Entity/Uncertainty Parser)          │
│  ├── ML Severity Engine (Scikit-learn + Explainability + Rule Fallback) │
│  ├── Duplicate Detection Engine (TF-IDF + Cosine + Geo + Time Window)   │
│  ├── Geospatial & Routing Engine (PostGIS + Shapely + OSRM + Nominatim) │
│  ├── Optimization Engine (OR-Tools / SciPy 4-Strategy Comparator)       │
│  ├── External Feed Sync (USGS + GDACS with source/cache tracking)       │
│  └── Notifications & Immutable Audit Logger                             │
└───────────────────────────────┬─────────────────────────────────────────┘
                                │ SQLAlchemy Transaction + SET LOCAL RLS Context
┌───────────────────────────────▼─────────────────────────────────────────┐
│ Neon PostgreSQL 17 + PostGIS 3.5.7 + Row-Level Security (RLS)           │
└─────────────────────────────────────────────────────────────────────────┘
```

## 4. Implementation Risks & Mitigations
1. **Free-tier cold starts (Render 15-min idle, Neon 5-min scale-to-zero):** Handled with explicit `/health` & `/ready` endpoints, SQLAlchemy `pool_pre_ping=True`, and clear frontend loading/retry UX.
2. **OSRM / Nominatim public server rate limits:** Mitigated via DB route caching, strict timeouts, custom User-Agent, and deterministic Haversine + road-status fallback (labeled clearly as an estimate when OSRM is unreachable).
3. **Synthetic ML training data:** Explicitly tagged `is_synthetic=True` in `model_versions` and UI evaluation panels; never represented as real-world clinical/operational accuracy.
4. **Concurrent inventory over-allocation:** Prevented using PostgreSQL `SELECT ... FOR UPDATE` row locks + `CHECK (allocated_quantity >= 0 AND allocated_quantity <= total_quantity)` constraints inside atomic DB transactions.
5. **Ephemeral disk on free backend hosts:** Uploaded photos are validated and stored safely; metadata is persisted in PostgreSQL with clear missing-file graceful handling if deployed on ephemeral containers.
