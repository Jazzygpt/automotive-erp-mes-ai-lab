\pset footer off
SELECT count(*) AS scans_stored,
       (SELECT count(*) FROM lidar.slot_observations) AS slots_stored,
       count(*) - count(DISTINCT (source_id, scan_id)) AS doubled
FROM lidar.scans;
\echo Latest scan, as the MES sees it:
SELECT o.slot_id AS slot, o.state,
       CASE WHEN o.state = 'EMPTY' THEN '-'
            WHEN o.fill_level IS NULL THEN 'not measured'
            ELSE round(o.fill_level * 100)::text || '%' END AS fill,
       round(o.hidden * 100)::text || '%' AS view_hidden
FROM lidar.slot_observations o
WHERE o.event_id = (SELECT event_id FROM lidar.scans ORDER BY scanned_at DESC LIMIT 1)
ORDER BY o.slot_id;
