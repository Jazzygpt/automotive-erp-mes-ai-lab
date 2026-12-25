import type { Draft, Order, SupplierOrder } from '../shared/types.ts'
import type { Db } from './db.ts'
import { listOrders, plural } from './orders.ts'
import { supplierOrders } from './suppliers.ts'

const SHIFT_HOURS = 8

export type MachineShift = { machine: string; good: number; rejected: number; stops: number; minutesStopped: number }
export type HandoverFacts = { shiftHours: number; machines: MachineShift[]; openOrders: Order[]; lateSupplierOrders: SupplierOrder[]; questionsWaiting: number }
export type SupplierFacts = SupplierOrder & { orderStatus: string | null }
export type FactPack = { id: string; kind: 'HANDOVER' | 'SUPPLIER'; ref: string; facts: HandoverFacts | SupplierFacts }

export class Refused extends Error {}

async function handoverFacts(db: Db): Promise<HandoverFacts> {
  const machines = await db.query<MachineShift>(
    `WITH s AS (
       SELECT machine_id, machine_status, sample_time,
              greatest(good_parts - lag(good_parts) OVER w, 0) AS good, greatest(rejected - lag(rejected) OVER w, 0) AS rejected,
              lag(machine_status) OVER w AS before, lead(sample_time) OVER w AS next
       FROM machine_samples WHERE sample_time > now() - make_interval(hours => $1)
       WINDOW w AS (PARTITION BY machine_id ORDER BY sample_time))
     SELECT machine_id AS machine, coalesce(sum(good), 0)::int AS good, coalesce(sum(rejected), 0)::int AS rejected,
            (count(*) FILTER (WHERE machine_status <> 'RUNNING' AND before IS DISTINCT FROM machine_status))::int AS stops,
            round(coalesce(sum(extract(epoch FROM coalesce(next, now()) - sample_time)) FILTER (WHERE machine_status <> 'RUNNING'), 0) / 60)::int AS "minutesStopped"
     FROM s GROUP BY 1 ORDER BY 1`, [SHIFT_HOURS])
  const waiting = await db.query<{ n: number }>(
    `SELECT count(*) AS n FROM helpdesk.questions q JOIN helpdesk.question_groups g ON g.id = q.group_id
     WHERE g.guide IS NULL AND q.asked_at > now() - make_interval(hours => $1)`, [SHIFT_HOURS])
  return {
    shiftHours: SHIFT_HOURS,
    machines: machines.rows,
    openOrders: (await listOrders(db)).filter((o) => !o.finished),
    lateSupplierOrders: (await supplierOrders(db)).filter((s) => s.daysLate > 0),
    questionsWaiting: waiting.rows[0]!.n,
  }
}

async function supplierFacts(db: Db, po: string): Promise<SupplierFacts> {
  const order = (await supplierOrders(db)).find((s) => s.po === po)
  if (!order) throw new Refused(`${po} is not an open supplier order`)
  const work = order.orderId ? (await listOrders(db)).find((o) => o.id === order.orderId) : undefined
  return { ...order, orderStatus: work?.headline ?? null }
}

/** Collects the facts and stores them, so every draft can be checked against exactly what its writer saw. */
export async function collectFacts(db: Db, kind: 'HANDOVER' | 'SUPPLIER', po?: string): Promise<FactPack> {
  if (kind === 'SUPPLIER' && !po) throw new Refused('Choose a supplier order')
  const ref = kind === 'SUPPLIER' ? po! : 'Current shift'
  const facts = kind === 'SUPPLIER' ? await supplierFacts(db, ref) : await handoverFacts(db)
  const { rows } = await db.query<{ id: string }>('INSERT INTO helpdesk.fact_packs (kind, ref, facts) VALUES ($1, $2, $3) RETURNING id', [kind, ref, facts])
  return { id: rows[0]!.id, kind, ref, facts }
}

/** The free writer: fixed sentences filled with facts. Used when Claude is not connected. */
export function writeByRules(pack: Pick<FactPack, 'kind' | 'facts'>): string {
  if (pack.kind === 'SUPPLIER') {
    const f = pack.facts as SupplierFacts
    const late = f.daysLate > 0
    return [
      `Subject: ${f.po}: ${late ? 'late delivery' : 'delivery check'}`, '', 'Hello,', '',
      late
        ? `We are still waiting for ${f.missing} of ${f.ordered} x ${f.item} on ${f.po}. They were due on ${f.due}, ${plural(f.daysLate, 'day')} ago.`
        : `Can you confirm that ${f.missing} x ${f.item} on ${f.po} will arrive by ${f.due}?`,
      ...(late ? ['', 'Please tell us the new delivery date, and whether you can send part of the order sooner.'] : []),
      '', 'Thank you',
    ].join('\n')
  }
  const f = pack.facts as HandoverFacts
  const lines = [`Shift handover: last ${f.shiftHours} hours`, '', 'Needs attention']
  const issues = f.openOrders.flatMap((o) => o.problems.map((p) => `- ${o.id}: ${p.text} ${p.action}`))
  lines.push(...(issues.length ? issues : ['- Nothing reported.']), '', 'Orders')
  lines.push(...f.openOrders.map((o) => `- ${o.id} (${o.product}): ${o.headline}`), '', 'Machines')
  lines.push(...f.machines.map((m) => `- ${m.machine}: ${m.good} good, ${m.rejected} rejected, ${plural(m.stops, 'stop')} (${m.minutesStopped} min).`))
  if (f.questionsWaiting) lines.push('', `${plural(f.questionsWaiting, 'operator question')} still ${f.questionsWaiting === 1 ? 'needs' : 'need'} a person.`)
  return lines.join('\n')
}

const numbersIn = (text: string) => (text.match(/\d[\d,]*(?:\.\d+)?/g) ?? []).map((n) => Number(n.replaceAll(',', '')))

/**
 * Finds figures in a draft that are not in its facts. This catches invented numbers.
 * It cannot catch a real number used in the wrong place, or one written as a word, so a person still reads every draft.
 */
export function unknownNumbers(body: string, facts: unknown): number[] {
  const known = new Set(numbersIn(JSON.stringify(facts)))
  return [...new Set(numbersIn(body))].filter((n) => !known.has(n))
}

export async function saveDraft(db: Db, packId: string, writtenBy: 'RULES' | 'CLAUDE', body: string): Promise<number> {
  const { rows } = await db.query<{ facts: unknown }>('SELECT facts FROM helpdesk.fact_packs WHERE id = $1', [packId])
  if (!rows[0]) throw new Refused('Unknown fact pack. Collect the facts first')
  const unknown = unknownNumbers(body, rows[0].facts)
  if (unknown.length) throw new Refused(`Draft refused. These numbers are not in the facts: ${unknown.join(', ')}`)
  const saved = await db.query<{ id: number }>('INSERT INTO helpdesk.drafts (fact_pack_id, written_by, body) VALUES ($1, $2, $3) RETURNING id', [packId, writtenBy, body])
  return saved.rows[0]!.id
}

export async function listDrafts(db: Db): Promise<Draft[]> {
  const { rows } = await db.query<Draft>(
    `SELECT d.id, f.kind, f.ref, d.written_by AS "writtenBy", d.body, d.final_body AS "finalBody", d.status, d.created_at AS "createdAt",
            d.decided_by AS "decidedBy", d.decided_at AS "decidedAt", f.facts
     FROM helpdesk.drafts d JOIN helpdesk.fact_packs f ON f.id = d.fact_pack_id ORDER BY d.id DESC LIMIT 50`)
  return rows
}

/** Records a person's decision. Approving never sends anything: the person copies the text and sends it. */
export async function decide(db: Db, id: number, approve: boolean, name: string, finalBody?: string): Promise<void> {
  const { rowCount } = await db.query(
    `UPDATE helpdesk.drafts SET status = $2, decided_by = $3, decided_at = now(), final_body = CASE WHEN $2 = 'APPROVED' THEN coalesce($4, body) END
     WHERE id = $1 AND status = 'WAITING'`, [id, approve ? 'APPROVED' : 'REJECTED', name, finalBody ?? null])
  if (!rowCount) throw new Refused('This draft has already been decided')
}
