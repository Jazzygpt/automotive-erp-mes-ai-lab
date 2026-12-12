-- Inspect the latest sample for EACH source/session. Counters are cumulative.
SELECT DISTINCT ON (source_id, session_id)
  source_id, session_id, sequence, cell_id, work_order, state,
  good_count, reject_count, gap_before, source_timestamp, stored_at
FROM opcua.telemetry_samples
ORDER BY source_id, session_id, sequence DESC;

-- Expected zero rows: the schema enforces this invariant.
SELECT source_id, session_id, sequence, count(*)
FROM opcua.telemetry_samples
GROUP BY source_id, session_id, sequence HAVING count(*) > 1;

-- A missing sequence is not a zero-production interval.
SELECT event_id, source_id, session_id, sequence, gap_before
FROM opcua.telemetry_samples WHERE gap_before > 0
ORDER BY stored_at DESC LIMIT 20;

-- Work-order association is a reference only, not a verified ERP foreign key.
SELECT work_order, count(*) AS sample_rows, sum(gap_before) AS missing_samples
FROM opcua.telemetry_samples GROUP BY work_order;
