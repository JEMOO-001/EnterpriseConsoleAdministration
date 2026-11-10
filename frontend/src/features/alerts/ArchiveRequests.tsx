import { useEffect, useId, useState, useSyncExternalStore } from 'react'
import type { ArchiveRequestRecord } from '../../api/archive-requests'
import { ArchiveRequestsController } from './archive-requests-controller'
import { probeName } from './labels'

export function ArchiveRequests({
  context,
  onRestore,
}: {
  context: string
  onRestore: (record: ArchiveRequestRecord) => boolean
}) {
  const [controller] = useState(() => new ArchiveRequestsController(context))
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
      <h2 id={input + '-heading'}>Recorded archive requests</h2>
      <p>
        A recorded request proves only that an archive was requested. Exact matching saved evidence
        can confirm a commit; every other outcome stays unknown. Reading or restoring never resends.
      </p>
      <p>
        History holds up to 2,500 entries per account and 12,500 across the Console. At that limit
        archiving remains available without new history entries. Older, unreachable or unrecorded
        requests may be absent. Absence never proves that an archive was not saved. Archiving
        changes history membership; it does not recover health or create a backup.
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
        Load recorded archive requests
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
        <label htmlFor={input}>Original archive reference</label>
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
          Read recorded archive request
        </button>
      </form>
      {state.busy && <p role="status">Reading private archive requests…</p>}
      {(state.error || restoreError) && (
        <p className="error-notice" role="alert">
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
                    {probeName[record.proposal.probe]} ·{' '}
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
                Previous archive requests
              </button>
            )}
            {state.page.next_start !== -1 && (
              <button
                type="button"
                className="button button-secondary"
                disabled={state.busy}
                onClick={() => void controller.page(state.page!.next_start)}
              >
                Older archive requests
              </button>
            )}
          </div>
        </>
      )}
      {state.record && (
        <div className="operations-evidence">
          <h3>{state.record.outcome ? 'Confirmed saved archive' : 'Archive outcome unknown'}</h3>
          <p>
            Reference <code>{state.record.id}</code> · {probeName[state.record.proposal.probe]} ·{' '}
            {new Date(state.record.requested_at).toLocaleString()}
          </p>
          <p>
            Original selection: {state.record.proposal.event_ids.length} evaluations. Recent:{' '}
            {state.record.proposal.retained_evaluations} · Archived:{' '}
            {state.record.proposal.archived_evaluations}.
          </p>
          <details>
            <summary>Review original selected evaluation IDs</summary>
            <ul className="reference-list">
              {state.record.proposal.event_ids.map((id) => (
                <li key={id}>
                  <bdi>{id}</bdi>
                </li>
              ))}
            </ul>
          </details>
          {state.record.outcome ? (
            <p>
              Saved at {state.record.outcome.archived_at}. Read current local status separately.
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
                  : 'Inspect or finish the current action first. Its evidence was not replaced.',
              )
            }
          >
            Restore archive reference for status checks
          </button>
          <p className="check-meta">
            Restoration sends no request and restores no consent. Unknown becomes the locked current
            archive; other unresolved references remain preserved.
          </p>
        </div>
      )}
    </section>
  )
}
