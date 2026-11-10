import { useEffect, useId, useState, useSyncExternalStore } from 'react'
import type { IncidentRequestRecord } from '../../api/incident-requests'
import { IncidentRequestsController } from './incident-requests-controller'
import { IncidentMembers } from './IncidentMembers'

export function IncidentRequests({
  context,
  onRestore,
}: {
  context: string
  onRestore: (request: IncidentRequestRecord) => boolean
}) {
  const [controller] = useState(() => new IncidentRequestsController(context))
  const [reference, setReference] = useState(''),
    [restoreError, setRestoreError] = useState<string | null>(null)
  const input = useId(),
    state = useSyncExternalStore(controller.subscribe, controller.snapshot)
  useEffect(() => {
    controller.activate()
    return () => controller.dispose()
  }, [controller])
  return (
    <section className="operations-record" aria-labelledby={input + '-heading'}>
      <h3 id={input + '-heading'}>Recorded incident requests</h3>
      <p>
        A recorded request proves only that a local incident change was requested. Exact matching
        saved evidence can confirm a commit; other outcomes stay unknown. Reading or restoring never
        resends.
      </p>
      <p>
        History holds up to 12,500 entries per account and 125,000 across the Console. At that limit
        creation, notes and operator closing remain available without new history entries. Older,
        unreachable or unrecorded requests may be absent. Absence never proves that a change was not
        saved. Operator resolution does not settle health alerts or establish a shared cause.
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
        Load recorded incident requests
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
        <label htmlFor={input}>Original incident change reference</label>
        <input
          id={input}
          value={reference}
          disabled={state.busy}
          autoComplete="off"
          spellCheck={false}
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
          Read recorded incident request
        </button>
      </form>
      {state.busy && <p role="status">Reading private incident requests…</p>}
      {(state.error || restoreError) && (
        <p role="alert" className="error-notice">
          {state.error || restoreError}
        </p>
      )}
      {state.page && (
        <>
          {state.page.limited && (
            <p className="inspection-warning">
              Some requests or outcome links could not be verified. Their outcomes remain unknown.
            </p>
          )}
          {state.page.records.length ? (
            <ul className="reference-list">
              {state.page.records.map((request) => (
                <li key={request.id}>
                  <button
                    type="button"
                    className="text-button"
                    disabled={state.busy}
                    onClick={() => {
                      setReference(request.id)
                      setRestoreError(null)
                      void controller.inspect(request.id)
                    }}
                  >
                    {request.proposal.title} · {request.proposal.action} ·{' '}
                    {request.outcome ? 'Confirmed saved' : 'Outcome unknown'} ·{' '}
                    {new Date(request.requested_at).toLocaleString()}
                  </button>
                  <code>{request.id}</code>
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
                Previous incident requests
              </button>
            )}
            {state.page.next_start !== -1 && (
              <button
                type="button"
                className="button button-secondary"
                disabled={state.busy}
                onClick={() => void controller.page(state.page!.next_start)}
              >
                Older incident requests
              </button>
            )}
          </div>
        </>
      )}
      {state.record && (
        <div className="operations-evidence">
          <h4>
            {state.record.outcome
              ? 'Confirmed saved operator change'
              : 'Incident change outcome unknown'}
          </h4>
          <p>
            {state.record.proposal.title} · {state.record.proposal.action} · Reference{' '}
            <code>{state.record.id}</code> · Incident{' '}
            <code>{state.record.proposal.incident_id}</code>.
          </p>
          {state.record.proposal.note && (
            <p style={{ whiteSpace: 'pre-wrap' }}>{state.record.proposal.note}</p>
          )}
          <p>
            Member evidence is the original request snapshot. Read current incident records
            separately.
          </p>
          <IncidentMembers members={state.record.proposal.members} />
          {state.record.outcome ? (
            <p>
              Saved at {state.record.outcome.changed_at}. Health and cause remain separately
              assessed.
            </p>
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
                  : 'Inspect or finish the current incident action first. Its evidence was not replaced.',
              )
            }
          >
            Restore incident reference for status checks
          </button>
          <p className="check-meta">
            Restoration sends no request and restores no consent. Unknown becomes the locked current
            incident action; another current action cannot be replaced.
          </p>
        </div>
      )}
    </section>
  )
}
