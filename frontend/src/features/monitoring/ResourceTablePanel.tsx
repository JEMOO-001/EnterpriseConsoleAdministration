import { useId, useState } from 'react'
import { RequestState } from '../../components/RequestState'
import { latestCompletedHour } from './comparison-hour'
import { useResourceTable } from './useResourceTable'
import { ResourceTableResults } from './ResourceTableResults'

export function ResourceTablePanel({
  source,
  reportRef,
  busy,
}: {
  source: string
  reportRef: string
  busy: boolean
}) {
  const [hourField, setHourField] = useState(latestCompletedHour)
  const heading = useId()
  const table = useResourceTable(source, reportRef, hourField, busy)
  const pending = busy || table.busy
  return (
    <section className="usage-series" aria-labelledby={heading}>
      <h3 id={heading}>Compare resources for one hour</h3>
      <p className="monitoring-intro">
        The last completed UTC hour loads automatically. Browse all returned resources, rank
        complete request-weighted averages or sums/maxima, and open their evidence. Changing the
        hour reads the selected report again.
      </p>
      <form
        className="content-filters monitoring-source-form"
        onSubmit={(event) => {
          event.preventDefault()
          table.read()
        }}
      >
        <label>
          Completed hour (UTC)
          <input
            type="datetime-local"
            step="3600"
            value={hourField}
            disabled={pending}
            onChange={(event) => setHourField(event.target.value)}
          />
        </label>
        <button className="button button-secondary" disabled={pending || !table.canRead}>
          {table.busy ? 'Reading resource evidence…' : 'Refresh resource table'}
        </button>
      </form>
      {!table.valid ? (
        <p role="status">Choose a completed UTC hour within the last 90 days.</p>
      ) : null}
      <RequestState loading={table.busy} error={table.error} hasData={Boolean(table.data)} />
      {table.data ? (
        <>
          <p className="monitoring-filter-help">
            {source} · {reportRef} · {table.data.hour_start} to {table.data.hour_end} (end
            excluded). Current native scope:{' '}
            {table.data.native_report_complete
              ? 'returned without a projection gap'
              : 'bounded or incomplete'}
            . Whole-site coverage remains unverified. Resources use private references; native names
            and paths are withheld. The native reader admits at most 40 metric/resource pairs, and
            retained history is shared across your reports.
          </p>
          {table.data.visibility_changed ? (
            <p role="status">
              Native visibility changed during this read. Lost statistics were withheld. Newly
              visible pairs require Refresh resource table.
            </p>
          ) : null}
          <p className="monitoring-filter-help">
            Native source checked: {table.data.source_checked_at}. Table checked:{' '}
            {table.data.checked_at}. Captures can be recorded or corrected at different times; these
            are not synchronized snapshots.
          </p>
          <ResourceTableResults
            key={`${table.data.source}:${table.data.report_ref}:${table.data.hour_start}:${table.data.checked_at}`}
            report={table.data}
            hourField={hourField}
            busy={pending}
          />
        </>
      ) : null}
    </section>
  )
}
