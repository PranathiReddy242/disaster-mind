# Deployment Guide & Free-Tier Operational Notes

## 1. Database (Neon PostgreSQL 17 + PostGIS + RLS)
1. Provisioned project `disaster-mind` on Neon (`aws-ap-southeast-1`).
2. Run migrations using owner credentials (`MIGRATION_DATABASE_URL`):
   ```bash
   cd backend
   alembic upgrade head
   ```
3. Run runtime API using least-privilege `disaster_mind_app` role (`DATABASE_URL`) so PostgreSQL Row-Level Security (RLS) and append-only `audit_logs` permissions are enforced at the database layer.
4. Run `python ml/train_severity_model.py` and `python scripts/seed_demo.py`.

## 2. Backend Hosting (Render Free Web Service)
- Blueprint provided in `render.yaml` + `backend/Dockerfile`.
- Configure environment variables (`DATABASE_URL`, `MIGRATION_DATABASE_URL`, `JWT_SECRET_KEY`, `CORS_ORIGINS=https://<your-vercel-domain>`).
- **Free-Tier Limitations:** Render free services spin down after 15 minutes of inactivity (30–60s cold start), use 512 MB RAM / 0.1–0.5 CPU, and have ephemeral local disks (uploaded photos will not persist across container restarts unless backed by external object storage).

## 3. Frontend Hosting (Vercel Hobby Tier)
- SPA rewrite configured in `frontend/vercel.json`.
- Set `VITE_API_BASE_URL=https://<your-render-service>.onrender.com/api/v1`.
- Deploy from `frontend/`:
  ```bash
  vercel --prod
  ```
- **Free-Tier Limitations:** Vercel Hobby tier is strictly for non-commercial personal/academic projects (100 GB bandwidth/mo, 1M CDN requests/mo).
