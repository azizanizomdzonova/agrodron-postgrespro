CREATE EXTENSION IF NOT EXISTS postgis;

CREATE TABLE IF NOT EXISTS farms (
    id BIGSERIAL PRIMARY KEY,
    name TEXT NOT NULL,
    region TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS fields (
    id BIGSERIAL PRIMARY KEY,
    farm_id BIGINT NOT NULL REFERENCES farms(id) ON DELETE RESTRICT,
    name TEXT NOT NULL,
    area_ha NUMERIC(10,2) NOT NULL CHECK (area_ha > 0),
    crop TEXT NOT NULL,
    boundary geometry(MultiPolygon, 4326),
    UNIQUE (farm_id, name)
);
CREATE INDEX IF NOT EXISTS fields_boundary_gix ON fields USING GIST(boundary);

CREATE TABLE IF NOT EXISTS drones (
    id BIGSERIAL PRIMARY KEY,
    serial_number TEXT NOT NULL UNIQUE,
    model TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'ready'
      CHECK (status IN ('ready','maintenance','retired')),
    max_flight_minutes INTEGER CHECK (max_flight_minutes > 0)
);

CREATE TABLE IF NOT EXISTS agronomists (
    id BIGSERIAL PRIMARY KEY,
    full_name TEXT NOT NULL,
    phone TEXT,
    active BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE IF NOT EXISTS flights (
    id BIGSERIAL PRIMARY KEY,
    field_id BIGINT NOT NULL REFERENCES fields(id) ON DELETE RESTRICT,
    drone_id BIGINT NOT NULL REFERENCES drones(id) ON DELETE RESTRICT,
    pilot_name TEXT NOT NULL,
    started_at TIMESTAMPTZ NOT NULL,
    ended_at TIMESTAMPTZ,
    flight_status TEXT NOT NULL DEFAULT 'completed'
      CHECK (flight_status IN ('planned','in_progress','completed','aborted')),
    route geometry(LineString, 4326),
    telemetry JSONB NOT NULL DEFAULT '{}'::jsonb,
    CHECK (ended_at IS NULL OR ended_at >= started_at)
);
CREATE INDEX IF NOT EXISTS flights_field_time_idx ON flights(field_id, started_at DESC);
CREATE INDEX IF NOT EXISTS flights_drone_time_idx ON flights(drone_id, started_at DESC);
CREATE INDEX IF NOT EXISTS flights_telemetry_gin ON flights USING GIN(telemetry);

CREATE TABLE IF NOT EXISTS observations (
    id BIGSERIAL PRIMARY KEY,
    flight_id BIGINT NOT NULL REFERENCES flights(id) ON DELETE CASCADE,
    issue_type TEXT NOT NULL,
    severity TEXT NOT NULL CHECK (severity IN ('low','medium','high','critical')),
    confidence NUMERIC(4,3) NOT NULL CHECK (confidence BETWEEN 0 AND 1),
    location geometry(Point, 4326) NOT NULL,
    description TEXT NOT NULL,
    image_uri TEXT,
    source_payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    observed_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (flight_id, issue_type, observed_at)
);
CREATE INDEX IF NOT EXISTS observations_location_gix ON observations USING GIST(location);
CREATE INDEX IF NOT EXISTS observations_flight_idx ON observations(flight_id);
CREATE INDEX IF NOT EXISTS observations_payload_gin ON observations USING GIN(source_payload);

CREATE TABLE IF NOT EXISTS tasks (
    id BIGSERIAL PRIMARY KEY,
    observation_id BIGINT NOT NULL UNIQUE REFERENCES observations(id) ON DELETE CASCADE,
    agronomist_id BIGINT REFERENCES agronomists(id) ON DELETE SET NULL,
    title TEXT NOT NULL,
    priority TEXT NOT NULL CHECK (priority IN ('low','medium','high','critical')),
    status TEXT NOT NULL DEFAULT 'open'
      CHECK (status IN ('open','in_progress','done','rejected')),
    due_at TIMESTAMPTZ NOT NULL,
    resolution_note TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS tasks_status_priority_idx ON tasks(status, priority, due_at);

CREATE TABLE IF NOT EXISTS task_events (
    id BIGSERIAL PRIMARY KEY,
    task_id BIGINT NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
    old_status TEXT,
    new_status TEXT NOT NULL,
    comment TEXT,
    changed_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE OR REPLACE FUNCTION log_task_status_change()
RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
  IF OLD.status IS DISTINCT FROM NEW.status THEN
    INSERT INTO task_events(task_id, old_status, new_status, comment)
    VALUES (NEW.id, OLD.status, NEW.status, NEW.resolution_note);
  END IF;
  NEW.updated_at = now();
  RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_task_status_change ON tasks;
CREATE TRIGGER trg_task_status_change
BEFORE UPDATE ON tasks
FOR EACH ROW EXECUTE FUNCTION log_task_status_change();

CREATE OR REPLACE VIEW v_observation_trace AS
SELECT o.id AS observation_id, o.issue_type, o.severity, o.confidence,
       ST_Y(o.location) AS latitude, ST_X(o.location) AS longitude,
       f.id AS flight_id, f.started_at, fld.id AS field_id, fld.name AS field_name,
       d.serial_number AS drone_serial, t.id AS task_id, t.priority, t.status
FROM observations o
JOIN flights f ON f.id=o.flight_id
JOIN fields fld ON fld.id=f.field_id
JOIN drones d ON d.id=f.drone_id
LEFT JOIN tasks t ON t.observation_id=o.id;
