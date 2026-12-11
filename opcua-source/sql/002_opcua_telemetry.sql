-- Run in the EXISTING manufacturing database. Adds only the opcua schema.
BEGIN;
CREATE SCHEMA IF NOT EXISTS opcua;
CREATE TABLE IF NOT EXISTS opcua.telemetry_samples (
    event_id uuid PRIMARY KEY,
    source_id text NOT NULL,
    session_id uuid NOT NULL,
    sequence bigint NOT NULL CHECK (sequence >= 0),
    source_timestamp timestamptz NOT NULL,
    received_at timestamptz NOT NULL,
    stored_at timestamptz NOT NULL DEFAULT now(),
    cell_id text NOT NULL,
    work_order text,
    state text NOT NULL CHECK (state IN ('RUN', 'DOWN')),
    good_count bigint NOT NULL CHECK (good_count >= 0),
    reject_count bigint NOT NULL CHECK (reject_count >= 0),
    gap_before bigint NOT NULL CHECK (gap_before >= 0),
    baseline boolean NOT NULL,
    event jsonb NOT NULL,
    UNIQUE(source_id, session_id, sequence),
    CHECK (event->>'schema_version' = 'zebline.opcua.sample.v1'),
    CHECK ((event->>'simulated')::boolean IS TRUE)
);
CREATE INDEX IF NOT EXISTS opcua_work_order_idx ON opcua.telemetry_samples(work_order, source_timestamp DESC);
COMMIT;
-- Node-RED's application role needs USAGE on opcua and SELECT/INSERT on this table.
-- No ERP records, existing production_events, or vision.inspection_results are changed.
