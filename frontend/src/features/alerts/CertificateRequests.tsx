import { useId, useState, useSyncExternalStore } from 'react'
import type { CertificateNoticesController } from './certificate-notices-controller'
import { CertificateSourceEvidence } from './CertificateNoticePreview'

export function CertificateRequests({ controller }: { controller: CertificateNoticesController }) {
  const state = useSyncExternalStore(controller.subscribe, controller.snapshot),
    id = useId()
  const [family, setFamily] = useState<'notice' | 'maintenance'>('notice'),
    [reference, setReference] = useState(''),
    [restoreError, setRestoreError] = useState<string | null>(null)
  const record = state.inspected
  return (
    <section className="operations-record" aria-labelledby={id + '-heading'}>
      <h3 id={id + '-heading'}>Recorded certificate requests</h3>
      <p>
        A recorded request is distinct from a confirmed saved result. Missing, older, unreachable or
        unrecorded requests leave outcomes unknown. Reading or restoring never resends or restores
        consent.
      </p>
      <div className="detail-actions">
        <button
          type="button"
          className="button button-secondary"
          disabled={state.busy}
          onClick={() => void controller.requests('notice')}
        >
          Load notice requests
        </button>
        <button
          type="button"
          className="button button-secondary"
          disabled={state.busy}
          onClick={() => void controller.requests('maintenance')}
        >
          Load maintenance requests
        </button>
      </div>
      <form
        onSubmit={(event) => {
          event.preventDefault()
          setRestoreError(null)
          if (!state.busy && /^[0-9a-f]{32}$/.test(reference))
            void controller.inspect(family, reference)
        }}
      >
        <label htmlFor={id + '-family'}>Request family</label>
        <select
          id={id + '-family'}
          value={family}
          disabled={state.busy}
          onChange={(event) => {
            setFamily(event.target.value as 'notice' | 'maintenance')
            controller.clearInspection()
            setRestoreError(null)
          }}
        >
          <option value="notice">Certificate notice</option>
          <option value="maintenance">Certificate maintenance</option>
        </select>
        <label htmlFor={id}>Original change reference</label>
        <input
          id={id}
          value={reference}
          autoComplete="off"
          spellCheck={false}
          disabled={state.busy}
          onChange={(event) => {
            setReference(event.target.value)
            controller.clearInspection()
            setRestoreError(null)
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
      {state.requests && (
        <>
          <p>
            {state.requestFamily === 'notice' ? 'Notice' : 'Maintenance'} request history.{' '}
            {state.requests.limited ? 'Some originals or links could not be verified.' : ''}
          </p>
          {state.requests.records.length ? (
            <ul className="reference-list">
              {state.requests.records.map((row) => (
                <li key={row.id}>
                  <button
                    type="button"
                    className="text-button"
                    disabled={state.busy}
                    onClick={() =>
                      void controller.inspect('family' in row ? 'maintenance' : 'notice', row.id)
                    }
                  >
                    {row.id} · {row.outcome ? 'Confirmed saved' : 'Outcome unknown'} ·{' '}
                    {row.requested_at}
                  </button>
                </li>
              ))}
            </ul>
          ) : (
            <p>
              No verified original is shown here. An empty limited page may still have a next page.
            </p>
          )}
          <div className="detail-actions">
            {state.requests.start > 0 && (
              <button
                type="button"
                className="button button-secondary"
                disabled={state.busy}
                onClick={() =>
                  void controller.requests(state.requestFamily, state.requests!.start - 20)
                }
              >
                Previous requests
              </button>
            )}
            {state.requests.next_start !== -1 && (
              <button
                type="button"
                className="button button-secondary"
                disabled={state.busy}
                onClick={() =>
                  void controller.requests(state.requestFamily, state.requests!.next_start)
                }
              >
                Older requests
              </button>
            )}
          </div>
        </>
      )}
      {record && (
        <div className="operations-evidence">
          <h4>{record.outcome ? 'Confirmed saved change' : 'Change outcome unknown'}</h4>
          <p>
            Original reference <code>{record.id}</code> · Requested {record.requested_at}.
          </p>
          {'family' in record ? (
            <p>
              {record.proposal.action} window {record.proposal.window.starts_at} to{' '}
              {record.proposal.window.ends_at}.
            </p>
          ) : (
            <CertificateSourceEvidence source={record.proposal.source} />
          )}
          {!record.outcome && (
            <p className="inspection-warning">
              Only the original request is verified; neither a commit nor a failure to commit is
              established.
            </p>
          )}
          <button
            type="button"
            className="button button-secondary"
            disabled={state.busy}
            onClick={() =>
              setRestoreError(
                controller.restore(record)
                  ? null
                  : 'The current action was not replaced. Inspect its exact evidence first.',
              )
            }
          >
            Restore reference for status checks
          </button>
        </div>
      )}
      {restoreError && (
        <p role="alert" className="error-notice">
          {restoreError}
        </p>
      )}
      <p className="check-meta">
        Explicit20-position pages. Notice originals125/account,12,500Console; maintenance
        originals1500/account,25,000Console across fixed policies. At recording limits permitted
        business actions still work without another history entry. Unknown restoration locks the
        matching current action; other duties and confirmed results cannot be replaced. After
        reloading, inspect retained references explicitly; earlier requests are not automatically
        reconciled.
      </p>
    </section>
  )
}
