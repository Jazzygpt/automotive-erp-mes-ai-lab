-- Factory help desk. Adds one new schema and changes nothing in the MES tables.
-- To undo: DROP SCHEMA helpdesk CASCADE;
SET client_min_messages = warning;
BEGIN;
CREATE SCHEMA IF NOT EXISTS helpdesk;

-- Open supplier orders. In the demo these are sample rows; a real site would copy them from ERP.
CREATE TABLE IF NOT EXISTS helpdesk.supplier_orders (
    po_number     text PRIMARY KEY,
    supplier      text NOT NULL,
    item          text NOT NULL,
    work_order_id text REFERENCES public.work_orders,
    qty_ordered   integer NOT NULL CHECK (qty_ordered > 0),
    qty_received  integer NOT NULL DEFAULT 0 CHECK (qty_received >= 0),
    due_date      date NOT NULL
);

-- The exact facts a draft was written from, kept so anyone can check the draft later.
CREATE TABLE IF NOT EXISTS helpdesk.fact_packs (
    id         uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    kind       text NOT NULL CHECK (kind IN ('HANDOVER', 'SUPPLIER')),
    ref        text NOT NULL,
    facts      jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS helpdesk.drafts (
    id           bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    fact_pack_id uuid NOT NULL REFERENCES helpdesk.fact_packs,
    written_by   text NOT NULL CHECK (written_by IN ('RULES', 'CLAUDE')),
    body         text NOT NULL CHECK (length(body) BETWEEN 1 AND 6000),
    status       text NOT NULL DEFAULT 'WAITING' CHECK (status IN ('WAITING', 'APPROVED', 'REJECTED')),
    created_at   timestamptz NOT NULL DEFAULT now(),
    decided_by   text,
    decided_at   timestamptz,
    final_body   text,
    CHECK (status = 'WAITING' OR (btrim(decided_by) <> '' AND decided_at IS NOT NULL)),
    CHECK ((status = 'APPROVED') = (final_body IS NOT NULL))
);

-- Questions that mean the same thing share a group. A published guide answers the whole group.
CREATE TABLE IF NOT EXISTS helpdesk.question_groups (
    id           bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    title        text NOT NULL,
    words        text[] NOT NULL,
    guide        text,
    guide_by     text,
    guide_at     timestamptz,
    CHECK ((guide IS NULL) = (guide_by IS NULL) AND (guide IS NULL) = (guide_at IS NULL))
);
CREATE TABLE IF NOT EXISTS helpdesk.questions (
    id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    asked_at      timestamptz NOT NULL DEFAULT now(),
    text          text NOT NULL,
    topic         text NOT NULL,
    work_order_id text,
    group_id      bigint REFERENCES helpdesk.question_groups,
    outcome       text NOT NULL CHECK (outcome IN ('LIVE_DATA', 'GUIDE', 'NEEDS_PERSON'))
);
CREATE INDEX IF NOT EXISTS questions_asked_idx ON helpdesk.questions (asked_at);

-- The database itself refuses to skip approval, decide twice, or change what was first written.
CREATE OR REPLACE FUNCTION helpdesk.draft_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'INSERT' THEN
        IF NEW.status <> 'WAITING' THEN RAISE EXCEPTION 'A new draft must wait for approval'; END IF;
    ELSIF OLD.status <> 'WAITING' THEN
        RAISE EXCEPTION 'Draft % has already been decided', OLD.id;
    ELSIF (NEW.body, NEW.written_by, NEW.fact_pack_id) IS DISTINCT FROM (OLD.body, OLD.written_by, OLD.fact_pack_id) THEN
        RAISE EXCEPTION 'The original draft cannot be changed';
    END IF;
    RETURN NEW;
END $$;
CREATE OR REPLACE TRIGGER draft_guard BEFORE INSERT OR UPDATE ON helpdesk.drafts
    FOR EACH ROW EXECUTE FUNCTION helpdesk.draft_guard();

-- The app signs in as this role: it can read production data but cannot change it.
DO $$ BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'helpdesk_app') THEN CREATE ROLE helpdesk_app LOGIN; END IF;
END $$;
GRANT USAGE ON SCHEMA public, helpdesk TO helpdesk_app;
GRANT SELECT ON public.work_orders, public.work_order_progress, public.machine_samples, public.machine_active_order,
    public.erp_production_batches, public.erp_production_baselines, helpdesk.supplier_orders TO helpdesk_app;
GRANT SELECT, INSERT ON helpdesk.fact_packs, helpdesk.questions TO helpdesk_app;
GRANT SELECT, INSERT, UPDATE ON helpdesk.drafts, helpdesk.question_groups TO helpdesk_app;
COMMIT;
