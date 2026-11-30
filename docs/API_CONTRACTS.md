# Disaster Mind — API Contracts (`/api/v1`)

## Authentication & Users
- `POST /api/v1/auth/register` — Public citizen registration (`role` forced to `citizen`).
- `POST /api/v1/auth/login` — Email + bcrypt password verification, creates `auth_sessions` row, returns JWT access + refresh tokens.
- `POST /api/v1/auth/refresh` — Rotates refresh token and issues new access token.
- `POST /api/v1/auth/logout` — Revokes active refresh session in PostgreSQL.
- `POST /api/v1/auth/password-reset/request` & `POST /api/v1/auth/password-reset/confirm` — Single-use hashed recovery token flow.
- `GET /api/v1/auth/me` & `PATCH /api/v1/auth/me` — Authenticated profile & language (`en`/`te`) preference.
- `GET /api/v1/auth/users` & `PATCH /api/v1/auth/users/{user_id}/role` — Admin-only role/zone management (audited).

## Emergency Incidents & AI Pipeline
- `POST /api/v1/incidents/parse-nlp` — Live NLP pre-check returning extracted entities, ambiguities, and clarification prompts.
- `POST /api/v1/incidents` — Creates incident, runs NLP extraction, ML severity prediction, duplicate detection, notifications, and audit log.
- `GET /api/v1/incidents` — Paginated, filtered list (`data_origin`, `category`, `verification_status`, `response_status`, `search`).
- `GET /api/v1/incidents/{id}` — Full incident details, latest extraction, ML explanation, timeline, and attachments.
- `POST /api/v1/incidents/{id}/attachments` — Validates JPEG/PNG/WEBP magic bytes (<= 5 MB) and stores attachment metadata.
- `POST /api/v1/incidents/{id}/verify` — Admin verification, official emergency level assignment, and responder assignment.
- `POST /api/v1/incidents/{id}/status` — Responder/Admin field status & road condition update.

## Geospatial, Facilities & Routing
- `GET /api/v1/facilities/hospitals`, `POST`, `PATCH` — Hospital records (supports `None` for unknown bed counts).
- `GET /api/v1/facilities/shelters`, `POST`, `PATCH` — Shelter records with remaining capacity calculation.
- `GET /api/v1/facilities/nearby?lat=&lon=&radius_km=` — Haversine-sorted nearby hospitals & shelters.
- `POST /api/v1/facilities/routes/{incident_id}` — Computes OSRM driving route (with transparent Haversine fallback when offline/rate-limited).

## Inventory & Mathematical Optimization
- `GET /api/v1/resources`, `POST`, `PATCH` — Inventory with PostgreSQL `available_quantity = total - allocated` & `CHECK` constraints.
- `GET /api/v1/resources/shortages` — Compares active incident demand against available database stock.
- `POST /api/v1/intelligence/optimize` — Executes all 4 allocation strategies (`fcfs`, `population_based`, `severity_only`, `multi_factor_optimization`) on identical DB state.
- `POST /api/v1/resources/allocations/{id}/decision` — Atomic `SELECT ... FOR UPDATE` approval/rejection preventing concurrent over-allocation.
- `POST /api/v1/resources/allocations/{id}/release` — Atomic release of unused allocated stock.

## Duplicates, Evaluation, Feeds & Governance
- `GET /api/v1/intelligence/duplicates`, `POST .../review`, `POST .../merge` — Admin-approved duplicate resolution (never auto-deletes).
- `GET /api/v1/intelligence/evaluation` — Held-out synthetic ML metrics, confusion matrix, and methodology documentation.
- `GET /api/v1/external-feeds`, `POST /api/v1/external-feeds/sync` — USGS Earthquakes & GDACS Alerts with caching & attribution.
- `GET /api/v1/notifications`, `GET /api/v1/audit-logs`, `GET /api/v1/analytics/summary`, `GET /api/v1/public/verified-alerts`.
