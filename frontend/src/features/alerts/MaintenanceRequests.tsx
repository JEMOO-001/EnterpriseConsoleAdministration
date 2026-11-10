import { useEffect, useId, useState, useSyncExternalStore } from 'react'
import type {
  MaintenanceRequestFamily,
  MaintenanceRequestRecord,
} from '../../api/maintenance-requests'
import { MaintenanceRequestsController } from './maintenance-requests-controller'

const policyNames: Record<string, string> = {
  portal: 'Portal endpoint',
  sharing: 'Sharing endpoint',
  job_health: 'Health collection jobs',
  job_inventory: 'Inventory collection jobs',
  job_monitoring: 'Monitoring collection jobs',
  job_metrics: 'Metric collection jobs',
}
export function MaintenanceRequests({
  context,
  family,
  onRestore,
}: {
  context: string
  family: MaintenanceRequestFamily
  onRestore: (request: MaintenanceRequestRecord) => boolean
}) {
  const [controller] = useState(() => new MaintenanceRequestsController(context, family))
  const [reference, setReference] = useState(''),
    [restoreError, setRestoreError] = useState<string | null>(null)
  const input = useId(),
    state = useSyncExternalStore(controller.subscribe, controller.snapshot)
  useEffect(() => {
    controller.activate()
    return () => controller.dispose()
  }, [controller])
  const title =
    family === 'maintenance' ? 'Endpoint maintenance requests' : 'Job maintenance requests'
  return (
    <section className="operations-record" aria-labelledby={input + '-heading'}>
      <h2 id={input + '-heading'}>{title}</h2>
      <p>
        A recorded request proves only that a save was requested. An exact matching saved change can
        confirm a commit. Other outcomes stay unknown. Reading or restoring never resends a change.
      </p>
      <p>
        History holds up to 1,500 entries per account and 25,000 across the Console, shared by
        endpoint and job maintenance. Scheduling and cancellation remain available at that limit
        without new history entries. Older, unreachable or unrecorded requests may be absent;
        absence never proves a change was not saved. These records do not establish current health
        or configuration.
      </p>
      <button
        type="button"
        className="button button-secondary"
        disabled={state.busy}
        onClick={() => {
          setRestoreError(null)
          void controller.page(0)
        }}
      >
        Load recorded requests
      </button>
      <form
        onSubmit={(event) => {
          event.preventDefault()
          if (!state.busy && /^[0-9a-f]{32}$/.test(reference)) {
            setRestoreError(null)
            void controller.inspect(reference)
          }
        }}
      >
        <label htmlFor={input}>Original maintenance reference</label>
        <input
          id={input}
          value={reference}
          autoComplete="off"
          spellCheck={false}
          disabled={state.busy}
          onChange={(event) => {
            setReference(event.target.value)
            setRestoreError(null)
            controller.clearRecord()
          }}
        />
        <button
          type="submit"
          className="button button-secondary"
          disabled={state.busy || !/^[0-9a-f]{32}$/.test(reference)}
        >
          Read recorded request
        </button>
      </form>
      {state.busy && <p role="status">Reading private maintenance requests…</p>}
      {(state.error || restoreError) && (
        <p className="error-notice" role="alert">
          {state.error || restoreError}
        </p>
      )}
      {state.page && (
        <>
          {state.page.limited && (
            <p className="inspection-warning">
              Some requests or saved outcome links could not be verified. Their outcomes remain
              unknown.
            </p>
          )}
          {state.page.records.length ? (
            <ul className="reference-list">
              {state.page.records.map((record) => (
                <li key={record.id}>
                  <button
                    type="button"
                    className="text-button"
                    disabled={state.busy}
                    onClick={() => {
                      setReference(record.id)
                      setRestoreError(null)
                      void controller.inspect(record.id)
                    }}
                  >
                    {policyNames[record.proposal.probe]} · {record.proposal.action} ·{' '}
                    {record.outcome ? 'Confirmed saved' : 'Outcome unknown'} ·{' '}
                    {new Date(record.requested_at).toLocaleString()}
                  </button>
                  <code>{record.id}</code>
                </li>
              ))}
            </ul>
          ) : (
            <p>
              No verified request is shown on this page. This absence resolves no earlier outcome.
            </p>
          )}
          <div className="detail-actions">
            {state.page.start > 0 && (
              <button
                type="button"
                className="button button-secondary"
                disabled={state.busy}
                onClick={() => void controller.page(state.page!.start - 20)}
              >
                Previous requests
              </button>
            )}
            {state.page.next_start !== -1 && (
              <button
                type="button"
                className="button button-secondary"
                disabled={state.busy}
                onClick={() => void controller.page(state.page!.next_start)}
              >
                Older requests
              </button>
            )}
          </div>
        </>
      )}
      {state.record && (
        <div className="operations-evidence">
          <h3>
            {state.record.outcome
              ? 'Confirmed saved maintenance change'
              : 'Maintenance save outcome unknown'}
          </h3>
          <p>
            Reference <code>{state.record.id}</code> · {policyNames[state.record.proposal.probe]} ·{' '}
            {state.record.proposal.action} · {new Date(state.record.requested_at).toLocaleString()}
          </p>
          <p>
            Window {state.record.proposal.window.starts_at} to{' '}
            {state.record.proposal.window.ends_at} (UTC). Reason:{' '}
            {state.record.proposal.window.reason.replaceAll('_', ' ')}.
          </p>
          {state.record.outcome ? (
            <p>Saved at {state.record.outcome.changed_at}. Read current policy separately.</p>
          ) : (
            <p className="inspection-warning">
              Only the original request is verified. No completed save or failure to save is
              established.
            </p>
          )}
          <button
            type="button"
            className="button button-secondary"
            disabled={state.busy}
            onClick={() =>
              setRestoreError(
                onRestore(state.record!)
                  ? null
                  : 'Inspect or finish the current action first. Its evidence was not replaced.',
              )
            }
          >
            Restore reference for status checks
          </button>
          <p className="check-meta">
            Restoration sends no request and restores no consent. An unknown reference becomes the
            locked current maintenance action. Other local duties remain preserved.
          </p>
        </div>
      )}
    </section>
  )
}
