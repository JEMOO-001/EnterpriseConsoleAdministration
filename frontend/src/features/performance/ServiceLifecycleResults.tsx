import { Link } from 'react-router-dom'
import type { ServiceLifecycleEvent, ServiceLifecycleResponse } from '../../api/service-lifecycle'

const utcTime = (value: string | null) =>
  value === null ? 'Not reported' : value.replace('T', ' ').replace(/(?:Z|[+-]00:00)$/, ' UTC')
const events: Record<ServiceLifecycleEvent['type'], string> = {
  created: 'Created',
  edited: 'Edited',
  stopped: 'Stopped',
  started: 'Started',
}

export function ServiceLifecycleResults({ result }: { result: ServiceLifecycleResponse }) {
  const report = result.data
  return (
    <>
      <dl className="operations-facts">
        <div>
          <dt>Configured probe alias</dt>
          <dd>
            <bdi>{report.probe}</bdi>
          </dd>
        </div>
        <div>
          <dt>Configured Server alias</dt>
          <dd>
            <bdi>{report.source}</bdi>
          </dd>
        </div>
        <div>
          <dt>Console read time</dt>
          <dd>{utcTime(report.checked_at)}</dd>
        </div>
        <div>
          <dt>Native last-modified marker</dt>
          <dd>{utcTime(report.last_modified_at)}</dd>
        </div>
      </dl>
      {report.events.length ? (
        <div
          className="table-scroll"
          role="region"
          tabIndex={0}
          aria-label="Reported service lifecycle events"
        >
          <table className="probe-table">
            <caption>
              {report.events.length} native events in the returned source order. History coverage is
              unknown.
            </caption>
            <thead>
              <tr>
                <th scope="col">Reported event</th>
                <th scope="col">Native event time (UTC)</th>
              </tr>
            </thead>
            <tbody>
              {report.events.map((event, index) => (
                <tr key={`${event.type}-${event.reported_at}-${index}`}>
                  <th scope="row">{events[event.type]}</th>
                  <td>{utcTime(event.reported_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <p>
          No lifecycle events were returned. This does not establish an absence of service changes.
        </p>
      )}
      <p className="operations-limits">
        Event and last-modified timestamps are native Unix milliseconds converted to UTC. Native and
        Console clocks are independent; a later native time does not establish ordering against the
        Console read. Recorded events do not establish a complete lifecycle or prove that an earlier
        baseline belongs to the same physical service.
      </p>
      <details className="monitoring-filter-details">
        <summary>Lifecycle evidence limits</summary>
        <ul className="inspection-notes">
          {report.interpretation.map((note, index) => (
            <li key={`${index}-${note}`}>{note}</li>
          ))}
        </ul>
      </details>
      {result.traceId ? (
        <p>
          <Link to={`/traces/${result.traceId}`}>Inspect this lifecycle read operation</Link>
        </p>
      ) : null}
    </>
  )
}
