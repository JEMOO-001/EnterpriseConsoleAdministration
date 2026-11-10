import { useEffect, useId, useState, useSyncExternalStore } from 'react'
import { Link } from 'react-router-dom'
import { CertificateEvidenceController } from './certificate-evidence-controller'
const labels = {
  critical: 'Less than 7 days at observation',
  warning: '7 to less than 30 days at observation',
  normal: '30 days or more at observation',
  unknown: 'Expiry unknown',
}
export function CertificateEvidence({ context }: { context: string }) {
  const [controller] = useState(() => new CertificateEvidenceController(context))
  const [reference, setReference] = useState('')
  const input = useId(),
    state = useSyncExternalStore(controller.subscribe, controller.snapshot)
  useEffect(() => {
    controller.activate()
    return () => controller.dispose()
  }, [controller])
  return (
    <section className="operations-record" aria-labelledby={input + '-heading'}>
      <h2 id={input + '-heading'}>Saved gateway certificate evidence</h2>
      <p>
        Read one completed inventory job’s exact private snapshot. Copy its reference from{' '}
        <Link to="/jobs">Collector jobs</Link>. This reads saved evidence and sends no notification.
      </p>
      <p>
        These dates describe the leaf certificate on a verified connection at its original
        observation. They do not establish current TLS trust, chain or revocation checks, rotation,
        other certificates or whole-system health. No target address is contacted.
      </p>
      <form
        onSubmit={(event) => {
          event.preventDefault()
          if (!state.busy && /^[0-9a-f]{32}$/.test(reference)) void controller.read(reference)
        }}
      >
        <label htmlFor={input}>Completed inventory job reference</label>
        <input
          id={input}
          value={reference}
          autoComplete="off"
          spellCheck={false}
          disabled={state.busy}
          onChange={(event) => {
            setReference(event.target.value)
            controller.clear()
          }}
        />
        <button
          type="submit"
          className="button button-secondary"
          disabled={state.busy || !/^[0-9a-f]{32}$/.test(reference)}
        >
          Read saved certificate evidence
        </button>
      </form>
      {state.busy && <p role="status">Reading private saved evidence…</p>}
      {state.error && (
        <p role="alert" className="error-notice">
          {state.error}
        </p>
      )}
      {state.page && (
        <div className="operations-evidence">
          <p>
            Job <code>{state.page.job_id}</code>. Read at {state.page.checked_at}.
          </p>
          {state.page.verified_snapshot ? (
            <>
              <p>
                Snapshot <code>{state.page.snapshot_id}</code> · Collection began{' '}
                {state.page.collected_at}.
              </p>
              {state.page.limited && (
                <p className="inspection-warning">
                  This saved inspection or some evidence is incomplete. Omitted or unusable evidence
                  remains unknown.
                </p>
              )}
              {state.page.records.length ? (
                <ul className="reference-list">
                  {state.page.records.map((row) => (
                    <li key={row.target}>
                      <strong>{row.target}</strong> · {labels[row.band]}
                      <p>
                        Observed {row.observed_at ?? 'Unknown'} · Valid from{' '}
                        {row.valid_from ?? 'Unknown'} · Valid until {row.valid_until ?? 'Unknown'}.
                      </p>
                    </li>
                  ))}
                </ul>
              ) : (
                <p>
                  No verified gateway certificate entry is shown on this resource page. This does
                  not establish that no certificates exist or that they are healthy.
                </p>
              )}
              <p className="check-meta">
                Examined {state.page.examined} saved resource positions on this page. Other resource
                categories consume positions. An empty page can have a next page.
              </p>
              <div className="detail-actions">
                {state.page.start > 0 && (
                  <button
                    type="button"
                    className="button button-secondary"
                    disabled={state.busy}
                    onClick={() => void controller.read(reference, state.page!.start - 20)}
                  >
                    Previous resources
                  </button>
                )}
                {state.page.next_start !== -1 && (
                  <button
                    type="button"
                    className="button button-secondary"
                    disabled={state.busy}
                    onClick={() => void controller.read(reference, state.page!.next_start)}
                  >
                    Next resources
                  </button>
                )}
              </div>
            </>
          ) : (
            <p className="inspection-warning">
              The exact saved snapshot or its correlation could not be verified. Certificate
              evidence remains unknown; another snapshot was not substituted.
            </p>
          )}
        </div>
      )}
      <p className="check-meta">
        Up to 20 resource positions per explicit page, at most 300 in a saved inventory report.
        Existing snapshots retain at most 20 per account, 1,000 per Portal and 30 days. Missing
        history does not establish current health. Expiry notification rules, scheduled evaluation
        and external delivery are still pending.
      </p>
    </section>
  )
}
