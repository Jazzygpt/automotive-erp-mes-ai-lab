BEGIN READ ONLY;
SELECT event FROM lidar.scans WHERE source_id = 'lidar-demo-rack' ORDER BY scanned_at DESC LIMIT 1;
COMMIT;
