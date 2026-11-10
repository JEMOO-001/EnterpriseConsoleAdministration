import { useId, useState } from 'react'
import { RequestState } from '../../components/RequestState'
import { CohortHistoryList } from './CohortHistoryList'
import { CohortSavedReport } from './CohortSavedReport'
import { useCohortHistory } from './useCohortHistory'

const utc = (value: string) => value.replace('T', ' ').replace(/(?:Z|[+-]00:00)$/, ' UTC')

export function CohortHistoryPanel() {
  const heading = useId()
  const hourId = useId()
  const [hour, setHour] = useState(() =>
    new Date(Math.floor(Date.now() / 3_600_000) * 3_600_000 - 3_600_000).toISOString().slice(0, 16),
  )
  const history = useCohortHistory(hour)
  return (
    <section aria-labelledby={heading}>
      <h2 id={heading}>Saved query captures</h2>
      <p>
        Browse your saved captures by UTC hour. This list reads private Console history. It does not
        run a new service query.
      </p>
      <div className="content-filters">
        <label htmlFor={hourId}>
          Capture start hour (UTC)
          <input
            id={hourId}
            type="datetime-local"
            step={3600}
            value={hour}
            onChange={(event) => {
              history.choose(null)
              setHour(event.target.value)
            }}
          />
        </label>
        <button
          className="button button-secondary"
          disabled={!history.canRefresh}
          onClick={history.refresh}
        >
          Refresh saved captures
        </button>
      </div>
      <p className="monitoring-filter-help">
        Choose a completed hour within retained history, up to 30 days. Captures started in the
        current hour appear here after the hour closes.
      </p>
      <RequestState loading={history.busy} error={history.error} hasData={Boolean(history.data)} />
      {history.data ? (
        <>
          <p className="monitoring-meta">
            Capture starts: {utc(history.data.hour_start)} to {utc(history.data.hour_end)} (end
            excluded). Read {utc(history.data.checked_at)}. Retention window:{' '}
            {history.data.retention_days} days.
          </p>
          <p className="operations-limits">
            Aliases are shown as recorded; their current target or relation to a native service is
            unverified. Operation success does not establish a successful query, an eligible
            comparison or complete history.
          </p>
          {history.data.truncated ? (
            <p>
              Additional matching records exist. At most the first 200 are loaded; filters apply
              only to loaded records.
            </p>
          ) : null}
          {history.data.unverified_records ? (
            <p>Some saved records could not be verified and were omitted.</p>
          ) : null}
          <CohortHistoryList
            key={history.data.checked_at}
            items={history.data.items}
            selectedId={history.selected?.trace_id}
            choose={history.choose}
          />
          {history.selected ? (
            <section aria-label="Selected saved query evidence">
              <div className="section-heading">
                <h3>Saved query evidence</h3>
                <button
                  className="button button-secondary"
                  disabled={history.savedBusy}
                  onClick={history.refreshSaved}
                >
                  Refresh saved evidence
                </button>
                <button className="button button-secondary" onClick={() => history.choose(null)}>
                  Close saved evidence
                </button>
              </div>
              <RequestState
                loading={history.savedBusy}
                error={history.savedError}
                hasData={Boolean(history.saved)}
              />
              {history.saved ? <CohortSavedReport report={history.saved} /> : null}
            </section>
          ) : null}
        </>
      ) : null}
    </section>
  )
}
