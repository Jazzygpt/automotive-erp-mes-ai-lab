import { useState } from 'react'
import type { Draft, SupplierOrder } from '../shared/types.ts'
import { api, useAction, useData } from './api.ts'

const WRITER = { RULES: 'Written by fixed rules, not AI', CLAUDE: 'Written by Claude' }
const when = (iso: string) => new Date(iso).toLocaleString('en-GB', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })

export function Drafts({ kind }: { kind: Draft['kind'] }) {
  const { data, error, reload } = useData<Draft[]>('drafts', 5)
  const make = useAction()
  const write = (po?: string) => make.run(async () => { await api('drafts/by-rules', { kind, po }); await reload() })
  const mine = data?.filter((d) => d.kind === kind)
  return (
    <section>
      <h2>{kind === 'HANDOVER' ? 'Shift handover' : 'Supplier follow-up'}</h2>
      {kind === 'HANDOVER'
        ? <button onClick={() => write()} disabled={make.busy}>Draft handover</button>
        : <SupplierList onDraft={write} busy={make.busy} />}
      {(make.error ?? error) && <p role="alert" className="error">{make.error ?? error}</p>}
      <h3 className="gap">Drafts</h3>
      {mine?.length === 0 && <p>No drafts yet.</p>}
      {mine?.map((d) => <DraftCard key={d.id} draft={d} reload={reload} />)}
    </section>
  )
}

function SupplierList({ onDraft, busy }: { onDraft: (po: string) => void; busy: boolean }) {
  const { data } = useData<SupplierOrder[]>('supplier-orders')
  if (data?.length === 0) return <p>Every supplier order has been delivered.</p>
  return (
    <div className="scroll">
      <table>
        <thead><tr><th>Order</th><th>Supplier</th><th>Still to come</th><th>Due</th><th><span className="hidden">Action</span></th></tr></thead>
        <tbody>
          {data?.map((s) => (
            <tr key={s.po}>
              <td>{s.po}</td><td>{s.supplier}</td><td>{s.missing} x {s.item}</td>
              <td className={s.daysLate ? 'late' : ''}>{s.due}{s.daysLate > 0 && `, ${s.daysLate} days late`}</td>
              <td><button className="second" disabled={busy} onClick={() => onDraft(s.po)} aria-label={`Draft message for ${s.po}`}>Draft message</button></td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function DraftCard({ draft: d, reload }: { draft: Draft; reload: () => Promise<void> }) {
  const [body, setBody] = useState(d.body)
  const [name, setName] = useState('')
  const [copied, setCopied] = useState(false)
  const { busy, error, run } = useAction()
  const decide = (approve: boolean) => run(async () => {
    await api(`drafts/${d.id}/decision`, { approve, name, finalBody: approve ? body : undefined })
    await reload()
  })
  const state = d.status === 'WAITING' ? 'Waiting for approval' : `${d.status === 'APPROVED' ? 'Approved' : 'Rejected'} by ${d.decidedBy}, ${when(d.decidedAt!)}`
  return (
    <article className={`draft ${d.status === 'WAITING' ? 'problem' : 'done'}`}>
      <div className="order-top"><div><h3>{d.ref}</h3><p className="quiet">{WRITER[d.writtenBy]}, {when(d.createdAt)}</p></div><span className="state">{state}</span></div>
      {d.status === 'WAITING' ? (
        <>
          <label htmlFor={`body-${d.id}`}>Check and correct the text</label>
          <textarea id={`body-${d.id}`} value={body} onChange={(e) => setBody(e.target.value)} rows={Math.min(22, body.split('\n').length + 2)} />
          <label htmlFor={`name-${d.id}`}>Your name</label>
          <div className="row">
            <input id={`name-${d.id}`} value={name} onChange={(e) => setName(e.target.value)} maxLength={60} />
            <button disabled={busy} onClick={() => decide(true)}>Approve</button>
            <button disabled={busy} className="second" onClick={() => decide(false)}>Reject</button>
          </div>
        </>
      ) : <pre>{d.finalBody ?? d.body}</pre>}
      {d.status === 'APPROVED' && (
        <button className="second" onClick={() => run(async () => { await navigator.clipboard.writeText(d.finalBody!); setCopied(true) })}>{copied ? 'Copied' : 'Copy text'}</button>
      )}
      {error && <p role="alert" className="error">{error}</p>}
      <details><summary>Facts used</summary><pre className="facts">{JSON.stringify(d.facts, null, 2)}</pre></details>
    </article>
  )
}
