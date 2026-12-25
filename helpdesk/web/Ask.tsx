import { type FormEvent, useState } from 'react'
import type { Answer } from '../shared/types.ts'
import { api, useAction } from './api.ts'

const SOURCE = { LIVE_DATA: 'From live MES data', GUIDE: 'From a published guide', NEEDS_PERSON: 'Needs a person' }

export function Ask() {
  const [text, setText] = useState('')
  const [asked, setAsked] = useState<{ question: string; answer: Answer }[]>([])
  const { busy, error, run } = useAction()
  const submit = (e: FormEvent) => {
    e.preventDefault()
    void run(async () => {
      const answer = await api<Answer>('questions', { text })
      setAsked((old) => [{ question: text, answer }, ...old])
      setText('')
    })
  }
  return (
    <section>
      <h2>Ask about an order</h2>
      <form onSubmit={submit} className="ask">
        <label htmlFor="q">Your question</label>
        <div className="row">
          <input id="q" value={text} onChange={(e) => setText(e.target.value)} placeholder="Where is order 101?" autoComplete="off" maxLength={300} />
          <button disabled={busy || text.trim().length < 3}>Ask</button>
        </div>
      </form>
      {error && <p role="alert" className="error">{error}</p>}
      <div aria-live="polite">
        {asked.map(({ question, answer }, i) => (
          <article key={asked.length - i} className={`answer ${answer.outcome === 'NEEDS_PERSON' ? 'problem' : 'good'}`}>
            <p className="quiet">{question}</p>
            <p className="headline">{answer.text}</p>
            {answer.evidence.length > 0 && <dl>{answer.evidence.map((x) => <div key={x.label}><dt>{x.label}</dt><dd>{x.value}</dd></div>)}</dl>}
            <span className="state">{SOURCE[answer.outcome]}</span>
          </article>
        ))}
      </div>
    </section>
  )
}
