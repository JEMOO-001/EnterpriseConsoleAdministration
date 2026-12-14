import { useState } from 'react'
import { buildPlan, planAsText, type MoveKind, type MovePlan } from './move-plan'
import { Card } from './kit'

const WORDS: Record<
  MoveKind,
  { title: string; lead: string; name: string; from: string; to: string; toHint: string }
> = {
  gateway: {
    title: 'Plan a gateway switch',
    lead: 'Switching the address people use is done on the server, not here. Write down the change and get a checklist with a way back.',
    name: 'Gateway name',
    from: 'Current address',
    to: 'New address',
    toHint: 'https://gis.example.com/portal',
  },
  'data-store': {
    title: 'Plan moving a data source',
    lead: 'Moving where a data source lives is done in ArcGIS Server Manager, not here. Write down the change and get a checklist with a way back.',
    name: 'Data source name',
    from: 'Where it is now',
    to: 'Where it should go',
    toHint: 'database server db2, database gis',
  },
}

/** Writes a checklist. It contacts nothing and changes nothing. */
export function MovePlanCard({
  kind,
  name = '',
  from = '',
}: {
  kind: MoveKind
  name?: string
  from?: string
}) {
  const words = WORDS[kind]
  const [values, setValues] = useState({ name, from, to: '' })
  const [plan, setPlan] = useState<MovePlan | null>(null)
  const [copied, setCopied] = useState(false)
  const input = { kind, ...values }
  const set = (key: 'name' | 'from' | 'to') => (value: string) => {
    setValues((current) => ({ ...current, [key]: value }))
    setPlan(null)
    setCopied(false)
  }
  return (
    <div className="j-plan">
      <Card tone="lav">
        <h2 style={{ fontSize: 20, marginTop: 0 }}>{words.title}</h2>
        <p className="j-muted">{words.lead}</p>
        <form
          onSubmit={(event) => {
            event.preventDefault()
            setPlan(buildPlan(input))
          }}
        >
          <div className="j-grid j-g3">
            <label className="j-field">
              <span>{words.name}</span>
              <input
                className="j-input"
                value={values.name}
                maxLength={200}
                onChange={(event) => set('name')(event.target.value)}
              />
            </label>
            <label className="j-field">
              <span>{words.from}</span>
              <input
                className="j-input"
                value={values.from}
                maxLength={200}
                onChange={(event) => set('from')(event.target.value)}
              />
            </label>
            <label className="j-field">
              <span>{words.to}</span>
              <input
                className="j-input"
                value={values.to}
                maxLength={200}
                placeholder={words.toHint}
                onChange={(event) => set('to')(event.target.value)}
              />
            </label>
          </div>
          <p className="j-muted">
            Never type a password or token here. Describe the place instead.
          </p>
          <button type="submit" className="j-btn">
            Write the plan
          </button>
        </form>
        {plan?.problems.length ? (
          <ul role="alert">
            {plan.problems.map((problem) => (
              <li key={problem}>{problem}</li>
            ))}
          </ul>
        ) : null}
        {plan?.steps.length ? (
          <div style={{ marginTop: 16 }}>
            {plan.steps.map((step) => (
              <section key={step.title}>
                <h3>{step.title}</h3>
                <ul>
                  {step.items.map((item) => (
                    <li key={item}>{item}</li>
                  ))}
                </ul>
              </section>
            ))}
            <button
              type="button"
              className="j-btn2"
              onClick={() => {
                void navigator.clipboard
                  ?.writeText(planAsText(input, plan))
                  .then(() => setCopied(true))
              }}
            >
              {copied ? 'Copied' : 'Copy the plan'}
            </button>
            <p className="j-muted">Nothing was changed. This is only a written plan.</p>
          </div>
        ) : null}
      </Card>
    </div>
  )
}
