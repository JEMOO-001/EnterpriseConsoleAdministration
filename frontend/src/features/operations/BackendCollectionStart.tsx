import { Play } from 'lucide-react'

const content = {
  monitoring: {
    title: 'Collect logs and service statistics',
    description:
      'Collect the sources selected in backend configuration. Each run verifies its separate Portal identity and saves private warning, error and existing statistics snapshots.',
    action: 'Run monitoring collector',
  },
  metrics: {
    title: 'Collect database and Windows metrics',
    description:
      'Read the fixed backend database and agent sources using a separate Portal identity and exact source grants. The worker saves private native observations; missing evidence stays unknown.',
    action: 'Run metric collector',
  },
}

export function BackendCollectionStart({
  kind,
  available,
  message,
  busy,
  onRun,
}: {
  kind: keyof typeof content
  available: boolean
  message: string
  busy: boolean
  onRun: () => void
}) {
  const heading = `${kind}-collector-heading`
  return (
    <section className="collector-start" aria-labelledby={heading}>
      <div>
        <h2 id={heading}>{content[kind].title}</h2>
        <p>{content[kind].description}</p>
        <p className="muted">{message}</p>
      </div>
      <button className="button button-primary" disabled={busy || !available} onClick={onRun}>
        <Play size={16} />
        {content[kind].action}
      </button>
    </section>
  )
}
