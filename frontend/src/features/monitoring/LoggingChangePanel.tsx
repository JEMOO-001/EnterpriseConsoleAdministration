import { Link } from 'react-router-dom'
import { savedLoggingActionPath } from '../../api/logging-changes'
import { RequestState } from '../../components/RequestState'
import { useLoggingChanges } from './useLoggingChanges'
import { loggingChangeLabels } from './logging-change-labels'

const utcTime = (value: string) => value.replace('T', ' ').replace(/(?:Z|[+-]00:00)$/, ' UTC')

export function LoggingChangePanel({ hourField, busy }: { hourField: string; busy: boolean }) {
  const changes = useLoggingChanges(hourField)
  const result = changes.data
  return (
    <section className="usage-series" aria-labelledby="logging-change-heading">
      <h3 id="logging-change-heading">Recorded logging events for this hour</h3>
      <p id="logging-change-help" className="monitoring-intro">
        Read only your private Console temporary-logging records for this completed UTC hour. The
        recorded source alias does not establish the current physical target or its association with
        the selected report resource above. Other operators and changes outside Console are
        excluded. These events do not establish complete coverage, service health or the cause of a
        slowdown.
      </p>
      <form
        className="content-filters monitoring-source-form"
        onSubmit={(event) => {
          event.preventDefault()
          if (!busy) changes.read()
        }}
      >
        <button
          className="button button-primary"
          disabled={busy || !changes.canRead}
          aria-describedby="logging-change-help"
        >
          {changes.busy ? 'Reading recorded logging events…' : 'Read recorded logging events'}
        </button>
      </form>
      <RequestState loading={changes.busy} error={changes.error} hasData={Boolean(result)} />
      {!changes.valid ? (
        <p className="monitoring-meta">
          Choose a completed UTC hour within the last 90 days in the hour field above.
        </p>
      ) : null}
      {result ? (
        <>
          <p className="monitoring-meta">
            Console recorded time from {utcTime(result.hour_start)} to {utcTime(result.hour_end)}{' '}
            (end excluded). Read {utcTime(result.checked_at)}. Current target association and period
            coverage are not established.
          </p>
          {result.truncated ? (
            <p role="status">Only the first 200 matching events are shown; more were recorded.</p>
          ) : null}
          {result.events.length ? (
            <div
              className="table-scroll"
              role="region"
              tabIndex={0}
              aria-label="Recorded logging events"
            >
              <table className="probe-table usage-points-table">
                <caption>
                  {result.events.length} owner-private Console events, oldest first. Recorded events
                  are separate from observed native settings and request certainty.
                </caption>
                <thead>
                  <tr>
                    <th scope="col">Console recorded time (UTC)</th>
                    <th scope="col">Recorded source alias</th>
                    <th scope="col">Recorded event</th>
                    <th scope="col">Saved action</th>
                  </tr>
                </thead>
                <tbody>
                  {result.events.map((event) => (
                    <tr key={event.id}>
                      <th scope="row">{utcTime(event.recorded_at)}</th>
                      <td>
                        <bdi>{event.source}</bdi>
                      </td>
                      <td>{loggingChangeLabels[event.stage]}</td>
                      <td>
                        <Link to={savedLoggingActionPath(event)}>Read saved action status</Link>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <p>
              No private retained logging events match this hour. This does not establish an absence
              of changes or normal operation.
            </p>
          )}
          <ul className="inspection-notes">
            {result.interpretation.map((note, index) => (
              <li key={`${index}-${note}`}>{note}</li>
            ))}
          </ul>
        </>
      ) : null}
    </section>
  )
}
