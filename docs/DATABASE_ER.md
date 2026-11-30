# Disaster Mind — Normalized PostgreSQL Relational Schema & ER Design

## 1. Entity-Relationship Overview

```mermaid
erDiagram
    profiles ||--o{ auth_sessions : "has"
    profiles ||--o{ password_reset_tokens : "requests"
    profiles ||--o{ incidents : "submits"
    profiles ||--o{ incidents : "verifies"
    profiles ||--o{ incidents : "assigned_responder"
    profiles ||--o{ notifications : "receives"
    profiles ||--o{ audit_logs : "performs"

    incidents ||--o{ incident_reports : "has_updates"
    incidents ||--o{ incident_attachments : "has_photos"
    incidents ||--o{ incident_extractions : "nlp_parses"
    incidents ||--o{ incident_predictions : "ml_scores"
    incidents ||--o{ incident_relationships : "source_or_target"
    incidents ||--o{ resource_allocations : "receives"
    incidents ||--o{ emergency_routes : "destination"

    model_versions ||--o{ incident_predictions : "produces"
    resource_centers ||--o{ resources : "stores"
    resource_centers ||--o{ emergency_routes : "origin"
    resources ||--o{ resource_allocations : "allocated_via"
```

## 2. Tables (17 Core Tables)
1. **`profiles`**: User identity, bcrypt password hash, role (`citizen`, `responder`, `admin`), full name, phone, preferred language (`en`, `te`), `is_demo`, `is_active`.
2. **`auth_sessions`**: Active refresh tokens (SHA-256 hashed), expiry, revocation state, IP/user-agent metadata.
3. **`password_reset_tokens`**: Short-lived hashed password recovery tokens with single-use `used_at` enforcement.
4. **`incidents`**: Primary incident record (`incident_code` e.g. `DM-2026-0001`, category, title, description, location_name, latitude, longitude, PostGIS `geom`, affected_population, injuries_count, missing_count, needs_medical, needs_food_water, needs_shelter, road_condition, verification_status, verified_emergency_level, response_status, assigned_responder_id, data_origin [`live`, `demo`, `external_verified`], timestamps).
5. **`incident_reports`**: Citizen follow-ups & responder field progress updates linked to an incident.
6. **`incident_attachments`**: Validated photo upload metadata (file path, MIME type, byte size, SHA-256 checksum).
7. **`incident_extractions`**: Structured NLP outputs (`extracted_entities` JSONB, `ambiguities` JSONB, `confidence`, `extraction_method`, `extracted_at`).
8. **`model_versions`**: Registered ML models (`model_name`, `version`, `algorithm`, `is_synthetic`, `metrics` JSONB, `limitations`, `artifact_path`, `is_active`).
9. **`incident_predictions`**: Explainable ML severity predictions (`predicted_level`, `confidence`, `probabilities` JSONB, `contributing_factors` JSONB, `prediction_method`, `model_version_id`, `predicted_at`).
10. **`incident_relationships`**: Duplicate/related incident candidate pairs (`source_incident_id`, `target_incident_id`, `text_similarity`, `distance_km`, `time_diff_minutes`, `overall_score`, `matching_signals`, `review_status`, `reviewed_by`).
11. **`hospitals`**: Hospital coordinates (PostGIS `geom`), emergency services, `available_beds` (nullable = Unknown), `total_beds` (nullable = Unknown), `contact_phone`, `source`, `last_verified_at`, `data_origin`.
12. **`shelters`**: Shelter coordinates (PostGIS `geom`), `capacity` (nullable = Unknown), `occupancy` (nullable = Unknown), computed remaining capacity, `facilities`, `accessibility_notes`, `verification_status`, `data_origin`.
13. **`resource_centers`**: Supply depots & hubs with coordinates (PostGIS `geom`), contact info, `data_origin`.
14. **`resources`**: Inventory items (`category`, `unit`, `total_quantity`, `allocated_quantity`, computed `available_quantity`, `status`, `center_id`) with strict DB CHECK constraints (`allocated_quantity >= 0 AND allocated_quantity <= total_quantity`).
15. **`resource_allocations`**: Proposed/approved/rejected/released/completed allocations linking `incident_id`, `resource_id`, `strategy`, `quantity`, `priority_score`, `explanation` JSONB, `status`, `approved_by`.
16. **`emergency_routes`**: Cached/computed routes between origin (resource center/hospital) and incident with distance, duration, `accessibility_status`, `source` (`osrm` or `haversine_fallback`), GeoJSON `geometry_geojson`.
17. **`notifications`**, **`audit_logs`**, **`external_data_sources`**: Database-backed event notifications, append-only audit trail (protected by DB rules/permissions against mutation), and tracked USGS/GDACS external feed sync snapshots.
