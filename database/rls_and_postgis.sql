-- ==============================================================================
-- Disaster Mind — PostGIS Geography Columns, Triggers, RLS Policies & Grants
-- Executed as part of database migration / setup on Neon PostgreSQL 17
-- ==============================================================================

-- 1. Ensure extensions exist
CREATE EXTENSION IF NOT EXISTS pgcrypto;
CREATE EXTENSION IF NOT EXISTS postgis;

-- 2. Add PostGIS geography(Point, 4326) columns + GIST indexes
ALTER TABLE incidents ADD COLUMN IF NOT EXISTS geom geography(Point, 4326);
ALTER TABLE hospitals ADD COLUMN IF NOT EXISTS geom geography(Point, 4326);
ALTER TABLE shelters ADD COLUMN IF NOT EXISTS geom geography(Point, 4326);
ALTER TABLE resource_centers ADD COLUMN IF NOT EXISTS geom geography(Point, 4326);

CREATE INDEX IF NOT EXISTS ix_incidents_geom ON incidents USING GIST (geom);
CREATE INDEX IF NOT EXISTS ix_hospitals_geom ON hospitals USING GIST (geom);
CREATE INDEX IF NOT EXISTS ix_shelters_geom ON shelters USING GIST (geom);
CREATE INDEX IF NOT EXISTS ix_resource_centers_geom ON resource_centers USING GIST (geom);

-- 3. Trigger function to keep PostGIS geom synchronized with latitude/longitude
CREATE OR REPLACE FUNCTION sync_geog_point() RETURNS trigger AS $$
BEGIN
    IF NEW.latitude IS NOT NULL AND NEW.longitude IS NOT NULL THEN
        NEW.geom := ST_SetSRID(ST_MakePoint(NEW.longitude, NEW.latitude), 4326)::geography;
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_incidents_geom ON incidents;
CREATE TRIGGER trg_incidents_geom BEFORE INSERT OR UPDATE OF latitude, longitude ON incidents
    FOR EACH ROW EXECUTE FUNCTION sync_geog_point();

DROP TRIGGER IF EXISTS trg_hospitals_geom ON hospitals;
CREATE TRIGGER trg_hospitals_geom BEFORE INSERT OR UPDATE OF latitude, longitude ON hospitals
    FOR EACH ROW EXECUTE FUNCTION sync_geog_point();

DROP TRIGGER IF EXISTS trg_shelters_geom ON shelters;
CREATE TRIGGER trg_shelters_geom BEFORE INSERT OR UPDATE OF latitude, longitude ON shelters
    FOR EACH ROW EXECUTE FUNCTION sync_geog_point();

DROP TRIGGER IF EXISTS trg_resource_centers_geom ON resource_centers;
CREATE TRIGGER trg_resource_centers_geom BEFORE INSERT OR UPDATE OF latitude, longitude ON resource_centers
    FOR EACH ROW EXECUTE FUNCTION sync_geog_point();

-- 4. Grant least-privilege runtime permissions to disaster_mind_app
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'disaster_mind_app') THEN
        GRANT USAGE ON SCHEMA public TO disaster_mind_app;
        GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO disaster_mind_app;
        GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO disaster_mind_app;
        -- Protect audit_logs against tampering (append-only for runtime role)
        REVOKE UPDATE, DELETE ON audit_logs FROM disaster_mind_app;
        -- Protect model_versions from arbitrary mutation
        REVOKE DELETE ON model_versions FROM disaster_mind_app;
    END IF;
END $$;

-- 5. Enable PostgreSQL Row-Level Security (RLS)
ALTER TABLE profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE incidents ENABLE ROW LEVEL SECURITY;
ALTER TABLE incident_reports ENABLE ROW LEVEL SECURITY;
ALTER TABLE incident_attachments ENABLE ROW LEVEL SECURITY;
ALTER TABLE incident_extractions ENABLE ROW LEVEL SECURITY;
ALTER TABLE incident_predictions ENABLE ROW LEVEL SECURITY;
ALTER TABLE notifications ENABLE ROW LEVEL SECURITY;
ALTER TABLE resource_allocations ENABLE ROW LEVEL SECURITY;
ALTER TABLE audit_logs ENABLE ROW LEVEL SECURITY;

-- Profiles RLS
DROP POLICY IF EXISTS profiles_select_policy ON profiles;
CREATE POLICY profiles_select_policy ON profiles FOR SELECT
    USING (
        current_setting('app.current_user_role', true) IN ('admin', 'system_auth')
        OR id::text = current_setting('app.current_user_id', true)
        OR role = 'responder'
    );

DROP POLICY IF EXISTS profiles_insert_policy ON profiles;
CREATE POLICY profiles_insert_policy ON profiles FOR INSERT
    WITH CHECK (current_setting('app.current_user_role', true) IN ('admin', 'system_auth', 'anonymous'));

DROP POLICY IF EXISTS profiles_update_policy ON profiles;
CREATE POLICY profiles_update_policy ON profiles FOR UPDATE
    USING (
        current_setting('app.current_user_role', true) IN ('admin', 'system_auth')
        OR id::text = current_setting('app.current_user_id', true)
    );

-- Incidents RLS
DROP POLICY IF EXISTS incidents_select_policy ON incidents;
CREATE POLICY incidents_select_policy ON incidents FOR SELECT
    USING (
        current_setting('app.current_user_role', true) IN ('admin', 'responder', 'system_auth')
        OR reported_by::text = current_setting('app.current_user_id', true)
        OR verification_status = 'verified'
    );

DROP POLICY IF EXISTS incidents_insert_policy ON incidents;
CREATE POLICY incidents_insert_policy ON incidents FOR INSERT
    WITH CHECK (
        current_setting('app.current_user_role', true) IN ('admin', 'responder', 'citizen', 'system_auth')
    );

DROP POLICY IF EXISTS incidents_update_policy ON incidents;
CREATE POLICY incidents_update_policy ON incidents FOR UPDATE
    USING (
        current_setting('app.current_user_role', true) IN ('admin', 'responder', 'system_auth')
        OR (
            current_setting('app.current_user_role', true) = 'citizen'
            AND reported_by::text = current_setting('app.current_user_id', true)
            AND verification_status = 'pending'
        )
    );

-- Incident children RLS (reports, attachments, extractions, predictions)
DROP POLICY IF EXISTS inc_reports_policy ON incident_reports;
CREATE POLICY inc_reports_policy ON incident_reports FOR ALL
    USING (
        current_setting('app.current_user_role', true) IN ('admin', 'responder', 'system_auth')
        OR EXISTS (
            SELECT 1 FROM incidents i
            WHERE i.id = incident_reports.incident_id
              AND (i.reported_by::text = current_setting('app.current_user_id', true) OR i.verification_status = 'verified')
        )
    );

DROP POLICY IF EXISTS inc_attachments_policy ON incident_attachments;
CREATE POLICY inc_attachments_policy ON incident_attachments FOR ALL
    USING (
        current_setting('app.current_user_role', true) IN ('admin', 'responder', 'system_auth')
        OR EXISTS (
            SELECT 1 FROM incidents i
            WHERE i.id = incident_attachments.incident_id
              AND (i.reported_by::text = current_setting('app.current_user_id', true) OR i.verification_status = 'verified')
        )
    );

DROP POLICY IF EXISTS inc_extractions_policy ON incident_extractions;
CREATE POLICY inc_extractions_policy ON incident_extractions FOR ALL
    USING (
        current_setting('app.current_user_role', true) IN ('admin', 'responder', 'system_auth')
        OR EXISTS (
            SELECT 1 FROM incidents i
            WHERE i.id = incident_extractions.incident_id
              AND (i.reported_by::text = current_setting('app.current_user_id', true) OR i.verification_status = 'verified')
        )
    );

DROP POLICY IF EXISTS inc_predictions_policy ON incident_predictions;
CREATE POLICY inc_predictions_policy ON incident_predictions FOR ALL
    USING (
        current_setting('app.current_user_role', true) IN ('admin', 'responder', 'system_auth')
        OR EXISTS (
            SELECT 1 FROM incidents i
            WHERE i.id = incident_predictions.incident_id
              AND (i.reported_by::text = current_setting('app.current_user_id', true) OR i.verification_status = 'verified')
        )
    );

-- Notifications RLS: strict user isolation
DROP POLICY IF EXISTS notifications_select_policy ON notifications;
CREATE POLICY notifications_select_policy ON notifications FOR SELECT
    USING (
        current_setting('app.current_user_role', true) IN ('admin', 'system_auth')
        OR user_id::text = current_setting('app.current_user_id', true)
    );

DROP POLICY IF EXISTS notifications_insert_policy ON notifications;
CREATE POLICY notifications_insert_policy ON notifications FOR INSERT
    WITH CHECK (true);

DROP POLICY IF EXISTS notifications_update_policy ON notifications;
CREATE POLICY notifications_update_policy ON notifications FOR UPDATE
    USING (
        current_setting('app.current_user_role', true) IN ('admin', 'system_auth')
        OR user_id::text = current_setting('app.current_user_id', true)
    );

-- Resource allocations RLS
DROP POLICY IF EXISTS allocations_select_policy ON resource_allocations;
CREATE POLICY allocations_select_policy ON resource_allocations FOR SELECT
    USING (
        current_setting('app.current_user_role', true) IN ('admin', 'responder', 'system_auth')
    );

DROP POLICY IF EXISTS allocations_write_policy ON resource_allocations;
CREATE POLICY allocations_write_policy ON resource_allocations FOR ALL
    USING (
        current_setting('app.current_user_role', true) IN ('admin', 'responder', 'system_auth')
    );

-- Audit logs RLS: append-only, admin readable
DROP POLICY IF EXISTS audit_logs_insert_policy ON audit_logs;
CREATE POLICY audit_logs_insert_policy ON audit_logs FOR INSERT
    WITH CHECK (true);

DROP POLICY IF EXISTS audit_logs_select_policy ON audit_logs;
CREATE POLICY audit_logs_select_policy ON audit_logs FOR SELECT
    USING (current_setting('app.current_user_role', true) IN ('admin', 'system_auth'));
