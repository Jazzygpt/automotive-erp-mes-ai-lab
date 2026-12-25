import { type FormEvent, useState } from 'react'
import type { QuestionGroup, Support } from '../shared/types.ts'
import { api, useAction, useData } from './api.ts'

export function SupportScreen() {
  const { data, error, reload } = useData<Support>('support')
  return (
    <section>
      <h2>Repeated questions</h2>
      {error && <p role="alert" className="error">{error}</p>}
      {data && (
        <>
          <p className="measure"><strong>{data.withoutPerson} of {data.asked}</strong> questions answered without a person in the last 30 days</p>
          {data.groups.map((g) => <Group key={g.id} group={g} reload={reload} />)}
        </>
      )}
    </section>
  )
}

function Group({ group: g, reload }: { group: QuestionGroup; reload: () => Promise<void> }) {
  const [guide, setGuide] = useState('')
  const [name, setName] = useState('')
  const { busy, error, run } = useAction()
  const publish = (e: FormEvent) => {
    e.preventDefault()
    void run(async () => { await api(`question-groups/${g.id}/guide`, { guide, name }); await reload() })
  }
  return (
    <article className={g.guide ? 'done' : 'problem'}>
      <div className="order-top"><h3>{g.title}</h3><span className="state">Asked {g.asked} {g.asked === 1 ? 'time' : 'times'}</span></div>
      {g.guide ? <><p className="guide">{g.guide}</p><p className="quiet">Guide by {g.guideBy}</p></> : (
        <details>
          <summary>Write a guide</summary>
          <form onSubmit={publish}>
            <label htmlFor={`guide-${g.id}`}>Answer for operators</label>
            <textarea id={`guide-${g.id}`} value={guide} onChange={(e) => setGuide(e.target.value)} rows={4} />
            <label htmlFor={`by-${g.id}`}>Your name</label>
            <div className="row"><input id={`by-${g.id}`} value={name} onChange={(e) => setName(e.target.value)} maxLength={60} /><button disabled={busy}>Publish guide</button></div>
            {error && <p role="alert" className="error">{error}</p>}
          </form>
        </details>
      )}
    </article>
  )
}
