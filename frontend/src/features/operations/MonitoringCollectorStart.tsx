import { Play } from 'lucide-react'

export function MonitoringCollectorStart({
  available,
  message,
  busy,
  onRun,
}: {
  available: boolean
  message: string
  busy: boolean
  onRun: () => void
}) {
  return (
    <section className="collector-start" aria-labelledby="monitoring-collector-heading">
      <div>
        <h2 id="monitoring-collector-heading">Collect logs and service statistics</h2>
        <p>
          Collect the sources selected in backend configuration. Each run verifies its separate
          Portal identity and saves private warning, error and existing statistics snapshots.
        </p>
        <p className="muted">{message}</p>
      </div>
      <button className="button button-primary" disabled={busy || !available} onClick={onRun}>
        <Play size={16} />
        Run monitoring collector
      </button>
    </section>
  )
}
