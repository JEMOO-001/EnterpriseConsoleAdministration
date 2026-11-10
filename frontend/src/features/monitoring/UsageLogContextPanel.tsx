import { RequestState } from '../../components/RequestState'
import { useUsageLogContext } from './useUsageLogContext'
import { UsageLogContextResults } from './UsageLogContextResults'

export function UsageLogContextPanel({
  source,
  reportRef,
  resourceRef,
  hourField,
  baselineField = '',
  busy,
}: {
  source: string
  reportRef: string
  resourceRef: string
  hourField: string
  baselineField?: string
  busy: boolean
}) {
  const context = useUsageLogContext(source, reportRef, resourceRef, hourField, baselineField)
  return (
    <section className="usage-series" aria-labelledby="usage-log-context-heading">
      <h3 id="usage-log-context-heading">Server logs for this hour</h3>
      <p id="usage-log-context-help" className="monitoring-intro">
        Use the UTC hour selected above to explicitly read this Server's warnings and errors,
        together with its current private hourly comparison. This is source and time context;
        service association and cause remain unknown. Context supports completed hours in the last
        90 days.
      </p>
      <button
        type="button"
        className="button button-primary"
        disabled={busy || !context.canRead}
        onClick={context.read}
        aria-describedby="usage-log-context-help"
      >
        {context.busy ? 'Reading Server and hour context…' : 'Read Server logs for this hour'}
      </button>
      {!context.valid ? (
        <p className="monitoring-filter-help">
          Choose a completed, aligned UTC hour within the last 90 days and a valid optional change
          boundary to read log context.
        </p>
      ) : null}
      <RequestState loading={context.busy} error={context.error} hasData={Boolean(context.data)} />
      {context.data ? <UsageLogContextResults result={context.data} /> : null}
    </section>
  )
}
