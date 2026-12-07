-- AgroDrone: additive migration for the official AgroDataBase case dataset.
-- Safe to run on the existing demo database: existing rows are not deleted.

CREATE TABLE IF NOT EXISTS pilots (
    id BIGSERIAL PRIMARY KEY,
    full_name TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS issue_types (
    id BIGSERIAL PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    is_problem BOOLEAN NOT NULL DEFAULT TRUE,
    description TEXT
);

CREATE TABLE IF NOT EXISTS image_records (
    id BIGSERIAL PRIMARY KEY,
    flight_id BIGINT NOT NULL REFERENCES flights(id) ON DELETE RESTRICT,
    file_path TEXT NOT NULL UNIQUE,
    captured_at TIMESTAMPTZ,
    source_folder TEXT,
    image_quality TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS image_records_flight_idx ON image_records(flight_id);

ALTER TABLE flights ADD COLUMN IF NOT EXISTS pilot_id BIGINT REFERENCES pilots(id) ON DELETE SET NULL;
ALTER TABLE flights ADD COLUMN IF NOT EXISTS source_flight_code TEXT;
ALTER TABLE flights ADD COLUMN IF NOT EXISTS source_report_code TEXT;
ALTER TABLE flights ADD COLUMN IF NOT EXISTS crew_name TEXT;
ALTER TABLE flights ADD COLUMN IF NOT EXISTS mission_code TEXT;
ALTER TABLE flights ADD COLUMN IF NOT EXISTS reported_frame_count INTEGER CHECK (reported_frame_count IS NULL OR reported_frame_count >= 0);
ALTER TABLE flights ADD COLUMN IF NOT EXISTS dispatch_result TEXT;
ALTER TABLE flights ADD COLUMN IF NOT EXISTS dispatch_note TEXT;
CREATE UNIQUE INDEX IF NOT EXISTS flights_source_code_uq ON flights(source_flight_code) WHERE source_flight_code IS NOT NULL;

-- The case contains cancelled flights without an end time. For completed flights,
-- an end time must be strictly later than the start time.
ALTER TABLE flights DROP CONSTRAINT IF EXISTS flights_end_after_start_strict;
ALTER TABLE flights ADD CONSTRAINT flights_end_after_start_strict
    CHECK (ended_at IS NULL OR ended_at > started_at);

ALTER TABLE observations ADD COLUMN IF NOT EXISTS issue_type_id BIGINT REFERENCES issue_types(id) ON DELETE RESTRICT;
-- Remove the old uniqueness rule: different image fragments
-- may share the same flight, issue type and observation time.
ALTER TABLE observations
    DROP CONSTRAINT IF EXISTS observations_flight_id_issue_type_observed_at_key;
ALTER TABLE observations ADD COLUMN IF NOT EXISTS image_record_id BIGINT REFERENCES image_records(id) ON DELETE RESTRICT;
ALTER TABLE observations ADD COLUMN IF NOT EXISTS fragment_code TEXT;
ALTER TABLE observations ADD COLUMN IF NOT EXISTS ndvi NUMERIC(5,3) CHECK (ndvi IS NULL OR ndvi BETWEEN -1 AND 1);
ALTER TABLE observations ADD COLUMN IF NOT EXISTS source_assessment TEXT;
ALTER TABLE observations ADD COLUMN IF NOT EXISTS source_image_quality TEXT;
ALTER TABLE observations ADD COLUMN IF NOT EXISTS source_action_priority TEXT;
-- Source CSV does not contain model confidence; NULL means "not supplied by source".
ALTER TABLE observations ALTER COLUMN confidence DROP NOT NULL;
-- The source dataset has no coordinates for individual image fragments.
ALTER TABLE observations ALTER COLUMN location DROP NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS observations_image_fragment_uq
    ON observations(image_record_id, fragment_code)
    WHERE image_record_id IS NOT NULL AND fragment_code IS NOT NULL;
CREATE INDEX IF NOT EXISTS observations_ndvi_idx ON observations(ndvi) WHERE ndvi IS NOT NULL;

ALTER TABLE tasks ADD COLUMN IF NOT EXISTS source_task_code TEXT;
ALTER TABLE tasks ADD COLUMN IF NOT EXISTS created_by_name TEXT;
ALTER TABLE tasks ADD COLUMN IF NOT EXISTS action_description TEXT;
ALTER TABLE tasks ADD COLUMN IF NOT EXISTS urgency_source TEXT;
ALTER TABLE tasks ADD COLUMN IF NOT EXISTS closed_at TIMESTAMPTZ;
ALTER TABLE tasks ADD COLUMN IF NOT EXISTS source_status TEXT;
CREATE UNIQUE INDEX IF NOT EXISTS tasks_source_code_uq ON tasks(source_task_code) WHERE source_task_code IS NOT NULL;

CREATE TABLE IF NOT EXISTS ground_inspections (
    id BIGSERIAL PRIMARY KEY,
    source_act_code TEXT NOT NULL UNIQUE,
    field_id BIGINT NOT NULL REFERENCES fields(id) ON DELETE RESTRICT,
    agronomist_id BIGINT REFERENCES agronomists(id) ON DELETE SET NULL,
    inspection_date DATE NOT NULL,
    crop TEXT NOT NULL,
    growth_phase TEXT,
    soil_moisture_pct NUMERIC(5,2) CHECK (soil_moisture_pct IS NULL OR soil_moisture_pct BETWEEN 0 AND 100),
    external_condition TEXT NOT NULL,
    related_flight_id BIGINT REFERENCES flights(id) ON DELETE SET NULL,
    recommendation TEXT
);
CREATE INDEX IF NOT EXISTS ground_inspections_field_date_idx
    ON ground_inspections(field_id, inspection_date DESC);

CREATE UNIQUE INDEX IF NOT EXISTS farms_name_uq ON farms(name);
CREATE UNIQUE INDEX IF NOT EXISTS agronomists_name_uq ON agronomists(full_name);

-- Database access roles. These are NOLOGIN group roles; the deployment/admin
-- assigns login users to them according to the organisation's policy.
DO $$ BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'agro_admin') THEN CREATE ROLE agro_admin NOLOGIN; END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'agro_agronomist') THEN CREATE ROLE agro_agronomist NOLOGIN; END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'agro_engineer') THEN CREATE ROLE agro_engineer NOLOGIN; END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'agro_drone_operator') THEN CREATE ROLE agro_drone_operator NOLOGIN; END IF;
END $$;

GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA public TO agro_admin;
GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public TO agro_admin;

GRANT SELECT ON farms, fields, drones, pilots, flights, image_records, issue_types,
    observations, tasks, task_events, ground_inspections TO agro_agronomist;
GRANT UPDATE (status, agronomist_id, resolution_note) ON tasks TO agro_agronomist;

GRANT SELECT ON drones, flights TO agro_engineer;
GRANT UPDATE (status) ON drones TO agro_engineer;

GRANT SELECT ON farms, fields, drones, pilots TO agro_drone_operator;
GRANT INSERT ON flights, image_records, observations TO agro_drone_operator;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO agro_drone_operator;
