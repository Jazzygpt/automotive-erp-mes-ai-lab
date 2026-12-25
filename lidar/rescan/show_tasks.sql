\pset footer off
SELECT task_id AS task, slot_id AS slot, trim_scale(erp_qty) AS erp, first_state AS first_scan, robot_state AS robot,
       status, decided_by, conclusion
FROM lidar.rescan_tasks ORDER BY task_id DESC LIMIT 8;
\echo Steps of the latest task:
SELECT to_char(at, 'HH24:MI:SS') AS time, new_status AS step, who, note
FROM lidar.rescan_history WHERE task_id = (SELECT max(task_id) FROM lidar.rescan_tasks) ORDER BY at;
