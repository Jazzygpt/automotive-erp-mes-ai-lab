-- Run once in the existing MES database. Does not modify production counts.
BEGIN;
CREATE SCHEMA IF NOT EXISTS vision;
CREATE TABLE IF NOT EXISTS vision.inspection_results (
    inspection_id uuid PRIMARY KEY,
    captured_at timestamptz NOT NULL,
    inspected_at timestamptz NOT NULL,
    stored_at timestamptz NOT NULL DEFAULT now(),
    cell_id text NOT NULL,
    camera_id text NOT NULL,
    work_order text,
    part_serial text,
    outcome text NOT NULL CHECK (outcome IN ('DETECTED', 'NOT_DETECTED')),
    event jsonb NOT NULL CHECK (event->>'schema_version' = '1.0')
);
CREATE INDEX IF NOT EXISTS inspections_work_order_idx
    ON vision.inspection_results(work_order, captured_at DESC);
COMMIT;
-- Node-RED's DB role needs USAGE on vision and SELECT/INSERT on the table.
-- Keep your existing role name; do not run as superuser in the application.
