-- Adds robot rescan tasks to the existing lidar tables. Only creates new things.
-- To undo: DROP TABLE lidar.rescan_history, lidar.rescan_tasks CASCADE; and drop the lidar.rescan_* functions.
--
-- WAITING -> APPROVED -> RUNNING -> SCANNED -> CONFIRMED     the robot agrees the stock record is wrong
--        \-> REJECTED        \          \----> CLEARED       the first scan could not see, and ERP was right
--                             \-----------\--> NEEDS_PERSON  no safe conclusion
SET client_min_messages = warning;
BEGIN;
CREATE TABLE IF NOT EXISTS lidar.rescan_tasks (
    task_id      bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    cell_id      text NOT NULL,
    slot_id      text NOT NULL,
    work_order   text NOT NULL,
    first_scan   uuid NOT NULL REFERENCES lidar.scans,
    first_state  text NOT NULL CHECK (first_state IN ('OCCUPIED', 'EMPTY', 'UNKNOWN')),
    problem      text NOT NULL CHECK (problem IN ('MISSING STOCK', 'UNRECORDED STOCK', 'SCAN AGAIN')),
    erp_qty      numeric NOT NULL CHECK (erp_qty >= 0),
    status       text NOT NULL DEFAULT 'WAITING' CHECK (status IN
                 ('WAITING', 'APPROVED', 'REJECTED', 'RUNNING', 'SCANNED', 'CONFIRMED', 'CLEARED', 'NEEDS_PERSON')),
    created_at   timestamptz NOT NULL DEFAULT now(),
    decided_by   text,
    decided_at   timestamptz,
    worker       text,
    attempts     integer NOT NULL DEFAULT 0,
    started_at   timestamptz,
    lease_until  timestamptz,
    robot_scan   uuid UNIQUE REFERENCES lidar.scans,
    robot_state  text CHECK (robot_state IN ('OCCUPIED', 'EMPTY', 'UNKNOWN')),
    erp_qty_now  numeric,
    conclusion   text,
    finished_at  timestamptz,
    -- The rule that matters most: nothing past WAITING exists without a named person's decision.
    CHECK (status = 'WAITING' OR (decided_by IS NOT NULL AND decided_at IS NOT NULL))
);
-- One open task per slot, so running the stock check twice cannot send the robot twice.
CREATE UNIQUE INDEX IF NOT EXISTS rescan_one_open_idx ON lidar.rescan_tasks (cell_id, slot_id)
    WHERE status IN ('WAITING', 'APPROVED', 'RUNNING', 'SCANNED');

CREATE TABLE IF NOT EXISTS lidar.rescan_history (
    task_id    bigint NOT NULL REFERENCES lidar.rescan_tasks,
    at         timestamptz NOT NULL DEFAULT clock_timestamp(),
    old_status text,
    new_status text NOT NULL,
    who        text,
    note       text
);

-- The database itself refuses any step that is out of order, and writes down every step that happens.
CREATE OR REPLACE FUNCTION lidar.rescan_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'INSERT' THEN
        IF NEW.status <> 'WAITING' THEN RAISE EXCEPTION 'A new task must wait for approval'; END IF;
    ELSIF (OLD.status, NEW.status) NOT IN (
            ('WAITING', 'APPROVED'), ('WAITING', 'REJECTED'), ('APPROVED', 'RUNNING'), ('RUNNING', 'RUNNING'),
            ('RUNNING', 'SCANNED'), ('RUNNING', 'NEEDS_PERSON'),
            ('SCANNED', 'CONFIRMED'), ('SCANNED', 'CLEARED'), ('SCANNED', 'NEEDS_PERSON')) THEN
        RAISE EXCEPTION 'Task % cannot go from % to %', OLD.task_id, OLD.status, NEW.status;
    END IF;
    RETURN NEW;
END $$;
CREATE OR REPLACE FUNCTION lidar.rescan_log() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    INSERT INTO lidar.rescan_history (task_id, old_status, new_status, who, note)
    VALUES (NEW.task_id, CASE WHEN TG_OP = 'UPDATE' THEN OLD.status END, NEW.status,
            CASE WHEN NEW.status IN ('APPROVED', 'REJECTED') THEN NEW.decided_by
                 WHEN NEW.status = 'WAITING' THEN 'stock check' ELSE NEW.worker END, NEW.conclusion);
    RETURN NULL;
END $$;
CREATE OR REPLACE TRIGGER rescan_guard BEFORE INSERT OR UPDATE ON lidar.rescan_tasks
    FOR EACH ROW EXECUTE FUNCTION lidar.rescan_guard();
CREATE OR REPLACE TRIGGER rescan_log AFTER INSERT OR UPDATE ON lidar.rescan_tasks
    FOR EACH ROW EXECUTE FUNCTION lidar.rescan_log();

-- Every function takes and returns JSON. Node-RED only passes messages through.
CREATE OR REPLACE FUNCTION lidar.rescan_create(p jsonb) RETURNS jsonb LANGUAGE plpgsql AS $$
DECLARE s lidar.scans; made int;
BEGIN
    SELECT * INTO s FROM lidar.scans WHERE source_id = p->>'source_id' AND scan_id = p->>'scan_id';
    IF NOT FOUND THEN RETURN jsonb_build_object('error', 'The MES does not have scan ' || (p->>'scan_id')); END IF;
    -- What the first scan saw is taken from the MES, not from the message.
    INSERT INTO lidar.rescan_tasks (cell_id, slot_id, work_order, first_scan, first_state, problem, erp_qty)
    SELECT s.cell_id, o.slot_id, p->>'work_order', s.event_id, o.state, i.problem, i.erp_qty
    FROM jsonb_to_recordset(p->'items') AS i(slot text, problem text, erp_qty numeric)
    JOIN lidar.slot_observations o ON o.event_id = s.event_id AND o.slot_id = i.slot
    ORDER BY o.slot_id
    ON CONFLICT (cell_id, slot_id) WHERE status IN ('WAITING', 'APPROVED', 'RUNNING', 'SCANNED') DO NOTHING;
    GET DIAGNOSTICS made = ROW_COUNT;
    RETURN jsonb_build_object('created', made, 'asked', jsonb_array_length(p->'items'));
END $$;

CREATE OR REPLACE FUNCTION lidar.rescan_decide(p jsonb) RETURNS jsonb LANGUAGE plpgsql AS $$
DECLARE t lidar.rescan_tasks; person text := left(btrim(coalesce(p->>'by', '')), 60);
BEGIN
    IF person = '' THEN RETURN jsonb_build_object('error', 'Type your name first'); END IF;
    IF jsonb_typeof(p->'approve') IS DISTINCT FROM 'boolean' THEN RETURN jsonb_build_object('error', 'No decision given'); END IF;
    UPDATE lidar.rescan_tasks SET decided_by = person, decided_at = now(),
           status = CASE WHEN (p->>'approve')::boolean THEN 'APPROVED' ELSE 'REJECTED' END,
           finished_at = CASE WHEN (p->>'approve')::boolean THEN NULL ELSE now() END,
           conclusion = CASE WHEN (p->>'approve')::boolean THEN NULL ELSE 'Rejected. The robot was not sent' END
    WHERE task_id = (p->>'task_id')::bigint AND status = 'WAITING' RETURNING * INTO t;
    IF NOT FOUND THEN RETURN jsonb_build_object('error', 'This task has already been decided'); END IF;
    RETURN to_jsonb(t);
END $$;

-- Gives a worker one approved task. A worker that crashed gets its own task back at once;
-- another worker can take it over only after 15 minutes. Three failed tries go to a person.
CREATE OR REPLACE FUNCTION lidar.rescan_claim(p jsonb) RETURNS jsonb LANGUAGE plpgsql AS $$
DECLARE t lidar.rescan_tasks; me text := nullif(btrim(p->>'worker'), '');
BEGIN
    IF me IS NULL THEN RETURN jsonb_build_object('error', 'No worker name'); END IF;
    UPDATE lidar.rescan_tasks SET status = 'NEEDS_PERSON', finished_at = now(),
           conclusion = 'The robot was stopped 3 times during this task'
    WHERE status = 'RUNNING' AND attempts >= 3 AND (worker = me OR lease_until < now());
    UPDATE lidar.rescan_tasks SET status = 'RUNNING', worker = me, attempts = attempts + 1, started_at = clock_timestamp(),
           lease_until = now() + interval '15 minutes'
    WHERE task_id = (SELECT task_id FROM lidar.rescan_tasks
                     WHERE status = 'APPROVED' OR (status = 'RUNNING' AND (worker = me OR lease_until < now()))
                     ORDER BY status = 'APPROVED', task_id LIMIT 1 FOR UPDATE SKIP LOCKED)
    RETURNING * INTO t;
    IF NOT FOUND THEN RETURN jsonb_build_object('task', NULL); END IF;
    RETURN jsonb_build_object('task', to_jsonb(t));
END $$;

-- Links the robot's stored scan to its task. The answer is read from the stored scan, not from the message.
CREATE OR REPLACE FUNCTION lidar.rescan_scanned(p jsonb) RETURNS jsonb LANGUAGE plpgsql AS $$
DECLARE t lidar.rescan_tasks; s lidar.scans; o lidar.slot_observations;
BEGIN
    SELECT * INTO t FROM lidar.rescan_tasks WHERE task_id = (p->>'task_id')::bigint FOR UPDATE;
    IF NOT FOUND OR t.status <> 'RUNNING' OR t.worker IS DISTINCT FROM p->>'worker' THEN
        RETURN jsonb_build_object('error', 'This task is not running for this worker'); END IF;
    SELECT * INTO s FROM lidar.scans WHERE source_id = 'robot-sim' AND scan_id = p->>'scan_id';
    IF NOT FOUND THEN RETURN jsonb_build_object('stored', false); END IF;
    SELECT * INTO o FROM lidar.slot_observations WHERE event_id = s.event_id AND slot_id = t.slot_id;
    IF NOT FOUND OR s.cell_id <> t.cell_id OR s.scanned_at < t.started_at - interval '5 seconds' THEN
        RETURN jsonb_build_object('error', 'This scan does not belong to this task'); END IF;
    UPDATE lidar.rescan_tasks SET robot_scan = s.event_id, robot_state = o.state,
           status = CASE WHEN o.state = 'UNKNOWN' THEN 'NEEDS_PERSON' ELSE 'SCANNED' END,
           finished_at = CASE WHEN o.state = 'UNKNOWN' THEN now() END,
           conclusion = CASE WHEN o.state = 'UNKNOWN'
                             THEN 'Robot could not tell: ' || coalesce(nullif(p->>'reason', ''), 'no reason given') END
    WHERE task_id = t.task_id RETURNING * INTO t;
    RETURN jsonb_build_object('stored', true, 'task', to_jsonb(t));
END $$;

-- Compares the robot's answer with ERP stock read again after the scan. Never changes ERP.
CREATE OR REPLACE FUNCTION lidar.rescan_finish(p jsonb) RETURNS jsonb LANGUAGE plpgsql AS $$
DECLARE t lidar.rescan_tasks; qty numeric := (p->>'erp_qty')::numeric; result text; words text;
BEGIN
    SELECT * INTO t FROM lidar.rescan_tasks WHERE task_id = (p->>'task_id')::bigint FOR UPDATE;
    IF NOT FOUND OR t.status <> 'SCANNED' THEN RETURN jsonb_build_object('error', 'This task has no scan to compare'); END IF;
    IF qty IS NULL THEN RETURN jsonb_build_object('error', 'No ERP quantity'); END IF;
    IF qty <> t.erp_qty THEN
        result := 'NEEDS_PERSON'; words := format('ERP stock changed from %s to %s during the check', trim_scale(t.erp_qty), trim_scale(qty));
    ELSIF t.first_state <> 'UNKNOWN' AND t.first_state <> t.robot_state THEN
        result := 'NEEDS_PERSON'; words := format('The two scans disagree: first %s, robot %s', t.first_state, t.robot_state);
    ELSIF t.robot_state = 'EMPTY' AND qty > 0 THEN
        result := 'CONFIRMED'; words := 'Missing stock. A person should correct the record';
    ELSIF t.robot_state = 'OCCUPIED' AND qty = 0 THEN
        result := 'CONFIRMED'; words := 'Unrecorded stock. A person should find out what it is';
    ELSE
        result := 'CLEARED'; words := 'The robot could see it, and ERP is right';
    END IF;
    UPDATE lidar.rescan_tasks SET status = result, conclusion = words, erp_qty_now = qty, finished_at = now()
    WHERE task_id = t.task_id RETURNING * INTO t;
    RETURN jsonb_build_object('task', to_jsonb(t));
END $$;

CREATE OR REPLACE FUNCTION lidar.rescan_list(p jsonb) RETURNS jsonb LANGUAGE sql STABLE AS $$
    SELECT coalesce(jsonb_agg(to_jsonb(t) ORDER BY t.finished_at IS NULL DESC, t.task_id DESC), '[]') FROM
        (SELECT * FROM lidar.rescan_tasks ORDER BY finished_at IS NULL DESC, task_id DESC LIMIT 50) t
$$;
COMMIT;
