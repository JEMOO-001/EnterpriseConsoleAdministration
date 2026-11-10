import type { AlertHistory as History, Evidence } from '../../api/alerts'
import { Link } from 'react-router-dom'

import { probeName } from './labels'

export function EvidenceList({ evidence }: { evidence: Evidence }) {
  return (
    <ul className="reference-list">
      {evidence.observations.map((item) => (
        <li key={item.job_id}>
          <span>
            {item.state} —{' '}
            {item.observed_at ? (
              <>
                observed{' '}
                <time dateTime={item.observed_at}>
                  {new Date(item.observed_at).toLocaleString()}
                </time>
              </>
            ) : (
              'observation unavailable here'
            )}
          </span>
          <div className="check-meta">
            Job <code>{item.job_id}</code>
            {item.trace_id && (
              <>
                {' '}
                · <Link to={`/traces/${item.trace_id}`}>Collection trace</Link>
              </>
            )}
          </div>
        </li>
      ))}
    </ul>
  )
}

export function AlertHistory({ history }: { history: History | null }) {
  if (!history) return null
  return (
    <section className="operations-record" aria-labelledby="alert-history-heading">
      <h2 id="alert-history-heading">
        {history.view === 'archived'
          ? 'Archived evaluations & recorded inbox entries'
          : 'Recent private evaluation history & inbox'}
      </h2>
      {history.events.length === 0 ? (
        <p>No saved evaluations.</p>
      ) : (
        <ul className="collector-runs">
          {history.events.map((event) => (
            <li key={event.id}>
              <strong>
                {probeName[event.probe]}: {event.outcome}
              </strong>
              {event.inbox && <span> · In-app notification recorded</span>}
              {event.suppressed && (
                <p>
                  In-app notification suppressed by maintenance window{' '}
                  <bdi>{event.maintenance_window_id}</bdi>. Alert evidence remains recorded.
                </p>
              )}
              <p>
                Evaluated{' '}
                <time dateTime={event.evaluated_at}>
                  {new Date(event.evaluated_at).toLocaleString()}
                </time>
                {' · '}Policy revision {event.revision}
              </p>
              <EvidenceList evidence={event.evidence} />
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
