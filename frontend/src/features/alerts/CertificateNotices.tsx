import { useEffect, useId, useState, useSyncExternalStore } from 'react'
import { CertificateNoticesController } from './certificate-notices-controller'
import { CertificateMaintenance } from './CertificateMaintenance'
import { CertificateNoticePreview, CertificateSourceEvidence } from './CertificateNoticePreview'
import { CertificateRequests } from './CertificateRequests'

export function CertificateNotices({ context }: { context: string }) {
  const [controller] = useState(() => new CertificateNoticesController(context)),
    state = useSyncExternalStore(controller.subscribe, controller.snapshot)
  const [job, setJob] = useState(''),
    [target, setTarget] = useState(''),
    [restoreError, setRestoreError] = useState<string | null>(null),
    id = useId()
  useEffect(() => {
    controller.activate()
    return () => controller.dispose()
  }, [controller])
  const locked = state.busy || state.uncertain || !!state.action
  return (
    <section className="operations-record" aria-labelledby={id + '-heading'}>
      <h2 id={id + '-heading'}>Private certificate expiry notices</h2>
      <p>
        Choose a saved inventory job and gateway key, load the private policy, then review and
        explicitly confirm a local notice. Evidence must be no older than30minutes at preview and
        final save. Less than30days is Warning, less than14 Elevated, less than7 Critical at the
        ORIGINAL observation.
      </p>
      <p>
        This saves a private in-app record only. It does not collect inventory, contact the gateway,
        send email or establish current certificate or system health. Deduplication concerns an
        observed destination and validity window at one threshold; dates do not identify a
        certificate.
      </p>
      <form
        onSubmit={(event) => {
          event.preventDefault()
          controller.select(job, target)
        }}
      >
        <label htmlFor={id + '-job'}>Saved inventory job reference</label>
        <input
          id={id + '-job'}
          value={job}
          disabled={locked}
          autoComplete="off"
          spellCheck={false}
          onChange={(event) => {
            setJob(event.target.value)
            controller.clearSelection()
          }}
        />
        <label htmlFor={id + '-target'}>Saved gateway key</label>
        <input
          id={id + '-target'}
          value={target}
          disabled={locked}
          autoComplete="off"
          spellCheck={false}
          onChange={(event) => {
            setTarget(event.target.value)
            controller.clearSelection()
          }}
        />
        <button
          type="submit"
          className="button button-secondary"
          disabled={
            locked || !/^[0-9a-f]{32}$/.test(job) || !/^[a-z][a-z0-9_-]{0,47}$/.test(target)
          }
        >
          Choose saved evidence
        </button>
      </form>
      {state.selection && (
        <p>
          Chosen job <code>{state.selection.job_id}</code> · Gateway{' '}
          <strong>{state.selection.target}</strong>.
        </p>
      )}
      <button
        type="button"
        className="button button-secondary"
        disabled={state.busy}
        onClick={() => void controller.loadPolicy()}
      >
        Load current private policy
      </button>
      {state.busy && <p role="status">Reading or saving private certificate records…</p>}
      {state.error && (
        <p role="alert" className="error-notice">
          {state.error}
        </p>
      )}
      {state.policy && (
        <>
          <p>
            Notice revision {state.policy.revision} · Recent{' '}
            {state.policy.recent_notice_count ?? state.policy.revision}/100 · Archived{' '}
            {state.policy.archived_notice_count ?? 0}/1000 · Read at {state.policy.checked_at}.
          </p>
          <button
            type="button"
            className="button button-secondary"
            disabled={
              locked ||
              !state.selection ||
              (state.policy.recent_notice_count ?? state.policy.revision) >= 100
            }
            onClick={() => void controller.previewNotice()}
          >
            Preview selected certificate notice
          </button>
          <CertificateMaintenance policy={state.policy} disabled={locked} controller={controller} />
        </>
      )}
      {state.action && (
        <CertificateNoticePreview
          key={state.action.family + state.action.preview.id}
          action={state.action}
          busy={state.busy}
          uncertain={state.uncertain}
          controller={controller}
        />
      )}
      <button
        type="button"
        className="button button-secondary"
        disabled={state.busy}
        onClick={() => void controller.history()}
      >
        Load saved certificate notices
      </button>
      {state.history && (
        <>
          {state.history.limited && (
            <p className="inspection-warning">Some saved entries could not be verified.</p>
          )}
          {state.history.records.length ? (
            <ul className="reference-list">
              {state.history.records.map((row) => (
                <li key={row.id}>
                  <CertificateSourceEvidence source={row.source} />
                  <p>
                    Confirmed saved {row.result!.evaluated_at} ·{' '}
                    {row.result!.inbox
                      ? 'Private in-app entry saved'
                      : 'Entry suppressed by certificate maintenance'}{' '}
                    · <code>{row.id}</code>.
                  </p>
                  <button
                    type="button"
                    className="button button-secondary"
                    disabled={state.busy}
                    onClick={() =>
                      setRestoreError(
                        controller.restoreSaved(row)
                          ? null
                          : 'The current action was not replaced.',
                      )
                    }
                  >
                    Restore confirmed save for status checks
                  </button>
                </li>
              ))}
            </ul>
          ) : (
            <p>
              No verified saved notice is shown here. This is not a current certificate-health
              assessment.
            </p>
          )}
          <div className="detail-actions">
            {state.history.start > 0 && (
              <button
                type="button"
                className="button button-secondary"
                disabled={state.busy}
                onClick={() => void controller.history(state.history!.start - 20)}
              >
                Previous saved notices
              </button>
            )}
            {state.history.next_start !== -1 && (
              <button
                type="button"
                className="button button-secondary"
                disabled={state.busy}
                onClick={() => void controller.history(state.history!.next_start)}
              >
                Older saved notices
              </button>
            )}
          </div>
        </>
      )}
      {restoreError && (
        <p role="alert" className="error-notice">
          {restoreError}
        </p>
      )}
      <CertificateRequests controller={controller} />
      <p className="check-meta">
        100 recent and 1,000 archived notices per account,10,000 retained across the Console;
        explicit archive preserves evidence and dedupe. Duplicate
        destination/validity-window/threshold notices refuse. Future fresh observations can
        establish a new threshold. Scheduling, external notification channels and dependency-aware
        grouping remain pending.
      </p>
    </section>
  )
}
