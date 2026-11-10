import { useEffect, useId, useState, useSyncExternalStore } from 'react'
import type { EvaluationRequest } from '../../api/evaluation-requests'
import { EvaluationRequestsController } from './evaluation-requests-controller'
import { EvidenceList } from './AlertHistory'
import { probeName } from './labels'

export function EvaluationRequests({
  context,
  onRestore,
}: {
  context: string
  onRestore: (request: EvaluationRequest) => boolean
}) {
  const [controller] = useState(() => new EvaluationRequestsController(context))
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
      <h2 id={input + '-heading'}>Recorded evaluation save requests</h2>
      <p>
        A recorded request does not prove that its evaluation was saved. Exact matching saved
        evidence can confirm a commit; every other outcome remains unknown. This view never resends.
      </p>
      <p>
        Request history holds up to 2,500 entries per account and 125,000 across the Console. At
        that limit evaluations and alert settlement remain available without new journal entries.
        Older, unreachable or unrecorded requests may be absent. Missing records never prove a save
        was absent. Maintenance, archives and incidents are not covered here.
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
        <label htmlFor={input}>Original evaluation reference</label>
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
      {state.busy && <p role="status">Reading private evaluation requests…</p>}
      {(state.error || restoreError) && (
        <p className="error-notice" role="alert">
          {state.error || restoreError}
        </p>
      )}
      {state.page && (
        <>
          {state.page.limited && (
            <p className="inspection-warning">
              Some original requests or outcome links could not be verified. Their outcomes remain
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
              No verified request is shown on this page. Earlier outcomes are not resolved by this
              absence.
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
              ? 'Confirmed saved evaluation'
              : 'Evaluation request outcome unknown'}
          </h3>
          <p>
            Reference <code>{state.record.id}</code> · {probeName[state.record.proposal.probe]} ·{' '}
            {new Date(state.record.requested_at).toLocaleString()}
          </p>
          {state.record.outcome?.result ? (
            <p>
              Saved result: {state.record.outcome.result.outcome}. This is a historical evaluation,
              not current environment health.
            </p>
          ) : (
            <p className="inspection-warning">
              Only the original request is verified. No completed save or failure to save is
              established.
            </p>
          )}
          <EvidenceList evidence={state.record.proposal.evidence} />
          <button
            type="button"
            className="button button-secondary"
            disabled={state.busy}
            onClick={() => {
              if (!onRestore(state.record!))
                setRestoreError(
                  'Finish or inspect the current action first. Its evidence was not replaced.',
                )
              else setRestoreError(null)
            }}
          >
            Restore reference for status checks
          </button>
          <p className="check-meta">
            Restoration sends no request and restores no consent. An unknown reference becomes the
            locked current evaluation. Other unresolved references remain preserved.
          </p>
        </div>
      )}
    </section>
  )
}
