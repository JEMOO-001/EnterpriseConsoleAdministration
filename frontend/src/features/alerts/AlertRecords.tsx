import { useEffect, useState, useSyncExternalStore } from 'react'
import { AlertRecordsController } from './alert-records-controller'
import { EvidenceList } from './AlertHistory'
import { probeName } from './labels'

export function AlertRecords({ context }: { context: string }) {
  const [controller] = useState(() => new AlertRecordsController(context))
  const [reference, setReference] = useState('')
  const state = useSyncExternalStore(controller.subscribe, controller.snapshot)
  useEffect(() => {
    controller.activate()
    return () => controller.dispose()
  }, [controller])
  const preview = state.record?.preview
  return (
    <section className="operations-record" aria-labelledby="alert-records-heading">
      <h2 id="alert-records-heading">Recorded evaluation outcomes</h2>
      <p>
        Read exact saved outcomes after a lost reply, page reload or new sign-in. This view cannot
        apply or resend an evaluation. Missing records leave earlier outcomes unknown.
      </p>
      <p>
        Only evaluations saved with a durable reference are listed. Older unlinked records remain in
        ordinary history. Each page examines up to 20 owned evaluations, including archived ones.
        Each listed record confirms that the local evaluation was saved; its health evidence can
        still be Unknown.
      </p>
      <button
        type="button"
        className="button button-secondary"
        disabled={state.busy}
        onClick={() => void controller.page(0)}
      >
        Load recorded outcomes
      </button>
      <form
        onSubmit={(event) => {
          event.preventDefault()
          if (!state.busy && /^[0-9a-f]{32}$/.test(reference)) void controller.inspect(reference)
        }}
      >
        <label htmlFor="alert-outcome-reference">Evaluation preview reference</label>
        <input
          id="alert-outcome-reference"
          value={reference}
          autoComplete="off"
          spellCheck={false}
          disabled={state.busy}
          onChange={(event) => {
            setReference(event.target.value)
            controller.clearRecord()
          }}
        />
        <button
          type="submit"
          className="button button-secondary"
          disabled={state.busy || !/^[0-9a-f]{32}$/.test(reference)}
        >
          Check saved outcome
        </button>
      </form>
      {state.busy && <p role="status">Reading private saved outcomes…</p>}
      {state.error && (
        <p className="error-notice" role="alert">
          {state.error} No evaluation was resent.
        </p>
      )}
      {state.page && (
        <>
          {state.page.limited && (
            <p className="inspection-warning">
              Some records on this page are unlinked or could not be verified. Their outcomes remain
              unknown here.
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
                      void controller.inspect(record.id)
                    }}
                  >
                    {probeName[record.probe]} · {record.result?.outcome} ·{' '}
                    {new Date(record.result!.evaluated_at).toLocaleString()}
                  </button>
                  <code>{record.id}</code>
                </li>
              ))}
            </ul>
          ) : (
            <p>
              No correlated outcome is shown on this page. This does not prove an earlier request
              failed or never committed.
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
                Previous outcomes
              </button>
            )}
            {state.page.next_start !== -1 && (
              <button
                type="button"
                className="button button-secondary"
                disabled={state.busy}
                onClick={() => void controller.page(state.page!.next_start)}
              >
                Older outcomes
              </button>
            )}
          </div>
        </>
      )}
      {preview?.result && (
        <div className="operations-evidence">
          <h3>Confirmed saved outcome — {probeName[preview.probe]}</h3>
          <p>
            Reference <code>{preview.id}</code> · saved result:{' '}
            <strong>{preview.result.outcome}</strong>
          </p>
          <p>
            This records a local evaluation at{' '}
            {new Date(preview.result.evaluated_at).toLocaleString()}. Read current alert status
            separately; this is not current whole-environment health.
          </p>
          <EvidenceList evidence={preview.result.evidence} />
        </div>
      )}
    </section>
  )
}
