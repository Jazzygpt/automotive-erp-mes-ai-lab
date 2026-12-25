-- Adds the lidar tables to the existing manufacturing database.
-- Only creates new things: production counts, batches and ERP references are not touched.
-- To undo: DROP SCHEMA lidar CASCADE;
BEGIN;
CREATE SCHEMA IF NOT EXISTS lidar;
CREATE TABLE IF NOT EXISTS lidar.scans (
    event_id   uuid PRIMARY KEY,
    source_id  text NOT NULL,
    scan_id    text NOT NULL,
    cell_id    text NOT NULL,
    scanned_at timestamptz NOT NULL,
    stored_at  timestamptz NOT NULL DEFAULT now(),
    simulated  boolean NOT NULL,
    event      jsonb NOT NULL CHECK (event->>'schema_version' = 'zebline.lidar.scan.v1'),
    UNIQUE (source_id, scan_id)
);
CREATE TABLE IF NOT EXISTS lidar.slot_observations (
    event_id   uuid NOT NULL REFERENCES lidar.scans ON DELETE CASCADE,
    slot_id    text NOT NULL,
    state      text NOT NULL CHECK (state IN ('OCCUPIED', 'EMPTY', 'UNKNOWN')),
    fill_level double precision CHECK (fill_level BETWEEN 0 AND 1),
    hidden     double precision NOT NULL CHECK (hidden BETWEEN 0 AND 1),
    dots       integer NOT NULL CHECK (dots >= 0),
    PRIMARY KEY (event_id, slot_id),
    CHECK (state <> 'UNKNOWN' OR fill_level IS NULL)
);
CREATE INDEX IF NOT EXISTS lidar_scans_time_idx ON lidar.scans (cell_id, scanned_at DESC);
COMMIT;
