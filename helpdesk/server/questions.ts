import type { Answer, Order, Support } from '../shared/types.ts'
import type { Db } from './db.ts'
import { Refused } from './drafts.ts'
import { listOrders } from './orders.ts'
import { supplierOrders } from './suppliers.ts'

const TOPICS = [
  ['MATERIAL', /\b(materials?|deliver(y|ies|ed)|suppliers?|blanks?|nuts?)\b/i],
  ['QUALITY', /\b(rejects?|rejected|quality|scrap rate)\b/i],
  ['MACHINE', /\b(machine|running|stopped|down)\b/i],
  ['STATUS', /\b(where|status|when|finish(ed)?|done|progress|left|late|ready|how many)\b/i],
] as const

const FILLER = new Set('a an the i we you my our your do does did is are was be to of on in at for it this that how where what when who why can could should please and or with me'.split(' '))

export const keyWords = (text: string) => [...new Set((text.toLowerCase().match(/[a-z]+/g) ?? []).filter((w) => w.length > 1 && !FILLER.has(w)))].sort()

/** Share of words two questions have in common: 1 means the same words, 0 means none. */
export function similarity(a: string[], b: string[]): number {
  const shared = a.filter((w) => b.includes(w)).length
  const all = new Set([...a, ...b]).size
  return all ? shared / all : 0
}

/** Finds the order from its full number or its last digits. Returns nothing if two orders could match. */
export function findOrder(text: string, orders: Order[]): Order | undefined {
  const full = orders.filter((o) => text.toUpperCase().includes(o.id.toUpperCase()))
  if (full.length === 1) return full[0]
  const numbers = text.match(/\d{2,}/g) ?? []
  const byEnd = orders.filter((o) => numbers.some((n) => o.id.endsWith(n)))
  return byEnd.length === 1 ? byEnd[0] : undefined
}

function fromLiveData(topic: string, o: Order, material: Awaited<ReturnType<typeof supplierOrders>>): Pick<Answer, 'text' | 'evidence'> {
  const problem = (code: string) => o.problems.filter((p) => p.code === code).map((p) => `${p.text} ${p.action}`)
  const signal = o.minutesSinceSignal === null ? 'none' : `${o.minutesSinceSignal} min ago`
  if (topic === 'MATERIAL') {
    const open = material.filter((m) => m.orderId === o.id)
    return {
      text: open.length ? open.map((m) => `${m.missing} of ${m.ordered} x ${m.item} still to come on ${m.po}, due ${m.due}${m.daysLate ? ` (${m.daysLate} days late)` : ''}.`).join(' ') : `No open supplier orders for ${o.id}.`,
      evidence: open.map((m) => ({ label: m.po, value: `${m.received} of ${m.ordered} received` })),
    }
  }
  if (topic === 'QUALITY') return {
    text: `${o.rejected} rejected and ${o.good} good: ${o.rejectPercent}% rejected. ${problem('HIGH_REJECTS').join(' ')}`.trim(),
    evidence: [{ label: 'Good', value: String(o.good) }, { label: 'Rejected', value: String(o.rejected) }],
  }
  if (topic === 'MACHINE') return {
    text: [...problem('NO_SIGNAL'), ...problem('MACHINE_STOPPED')].join(' ') || (o.finished ? `${o.id} is finished, so no machine is running it.` : `${o.machine} is running.`),
    evidence: [{ label: 'Machine', value: o.machine }, { label: 'State', value: o.machineStatus ?? 'unknown' }, { label: 'Last signal', value: signal }],
  }
  return {
    text: [o.headline, ...o.problems.map((p) => p.text)].join(' '),
    evidence: [{ label: 'Good parts', value: `${o.good} of ${o.target}` }, { label: 'Machine', value: o.machine }, { label: 'Last signal', value: signal }],
  }
}

/** Answers from live data if it can, then from a published guide. Otherwise it says a person is needed. Every question is logged. */
export async function ask(db: Db, text: string): Promise<Answer> {
  const orders = await listOrders(db)
  const order = findOrder(text, orders)
  const topic = TOPICS.find(([, pattern]) => pattern.test(text))?.[0] ?? 'OTHER'
  const log = (outcome: Answer['outcome'], topic: string, group: number | null) =>
    db.query('INSERT INTO helpdesk.questions (text, topic, work_order_id, group_id, outcome) VALUES ($1, $2, $3, $4, $5)', [text, topic, order?.id ?? null, group, outcome])

  if (order) {
    const about = topic === 'OTHER' ? 'STATUS' : topic
    await log('LIVE_DATA', about, null)
    return { outcome: 'LIVE_DATA', topic: about, orderId: order.id, ...fromLiveData(about, order, await supplierOrders(db)) }
  }

  const words = keyWords(text)
  const groups = await db.query<{ id: number; words: string[]; guide: string | null; guide_by: string | null }>('SELECT id, words, guide, guide_by FROM helpdesk.question_groups')
  const best = groups.rows.map((g) => ({ ...g, score: similarity(words, g.words) })).sort((a, b) => b.score - a.score)[0]
  let group = best && best.score >= 0.5 ? best : undefined
  if (group?.guide) {
    await log('GUIDE', topic, group.id)
    return { outcome: 'GUIDE', topic, orderId: null, text: group.guide, evidence: [{ label: 'Guide by', value: group.guide_by! }] }
  }
  const id = group?.id ?? (await db.query<{ id: number }>('INSERT INTO helpdesk.question_groups (title, words) VALUES ($1, $2) RETURNING id', [text, words])).rows[0]!.id
  await log('NEEDS_PERSON', topic, id)
  return {
    outcome: 'NEEDS_PERSON', topic, orderId: null, evidence: [],
    text: topic === 'OTHER' ? 'I do not have an answer for this yet. It has been logged for a person to answer.' : 'I could not tell which order you mean. Add the order number, for example 101.',
  }
}

export async function support(db: Db): Promise<Support> {
  const total = await db.query<{ asked: number; needPerson: number }>(
    `SELECT count(*) AS asked, count(*) FILTER (WHERE outcome = 'NEEDS_PERSON') AS "needPerson" FROM helpdesk.questions WHERE asked_at > now() - interval '30 days'`)
  const groups = await db.query<Support['groups'][number]>(
    `SELECT g.id, g.title, count(q.id) AS asked, max(q.asked_at) AS "lastAsked", g.guide, g.guide_by AS "guideBy"
     FROM helpdesk.question_groups g LEFT JOIN helpdesk.questions q ON q.group_id = g.id AND q.asked_at > now() - interval '30 days'
     GROUP BY g.id ORDER BY g.guide IS NULL DESC, asked DESC, g.id`)
  const { asked, needPerson } = total.rows[0]!
  return { asked, needPerson, withoutPerson: asked - needPerson, groups: groups.rows }
}

/** A person writes guides. AI does not, because it does not know this factory's procedures. */
export async function publishGuide(db: Db, groupId: number, guide: string, name: string): Promise<void> {
  const { rowCount } = await db.query('UPDATE helpdesk.question_groups SET guide = $2, guide_by = $3, guide_at = now() WHERE id = $1', [groupId, guide, name])
  if (!rowCount) throw new Refused('Unknown question')
}
