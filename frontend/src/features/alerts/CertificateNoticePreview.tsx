import { useId, useState } from 'react'
import type { CertificateAction } from '../../api/certificate-notices'
import type { CertSource } from '../../api/certificate-notice-contract'
import type { CertificateNoticesController } from './certificate-notices-controller'

export function CertificateSourceEvidence({ source }: { source: CertSource }) {
  return (
    <div className="operations-evidence">
      <p>
        Target <strong>{source.evidence.target}</strong> · {source.threshold} threshold at the saved
        observation.
      </p>
      <p>
        Observed {source.evidence.observed_at}. Valid from {source.evidence.valid_from} until{' '}
        {source.evidence.valid_until}.
      </p>
      <p>
        Job <code>{source.job_id}</code> · Snapshot <code>{source.snapshot_id}</code>.
      </p>
      <p className="check-meta">
        Historical leaf-certificate evidence; current TLS trust, rotation, other certificates and
        whole-system health remain separately assessed.
      </p>
    </div>
  )
}
export function CertificateNoticePreview({
  action,
  busy,
  uncertain,
  controller,
}: {
  action: CertificateAction
  busy: boolean
  uncertain: boolean
  controller: CertificateNoticesController
}) {
  const [confirmedPreview, setConfirmedPreview] = useState<CertificateAction['preview'] | null>(
    null,
  )
  const input = useId()
  const preview = action.preview
  const confirmed = confirmedPreview === preview
  const canApply = preview.state === 'preview' && !uncertain && !busy
  return (
    <section className="operations-record" aria-labelledby={input + '-heading'}>
      <h3 id={input + '-heading'}>
        {action.family === 'notice'
          ? 'Private certificate notice preview'
          : 'Certificate maintenance preview'}
      </h3>
      {action.family === 'notice' ? (
        <>
          <CertificateSourceEvidence source={action.preview.source} />
          <p>
            {action.preview.suppressed
              ? 'This save records the evidence but suppresses its new in-app entry.'
              : 'This save adds one private in-app entry. It sends no external notification.'}
          </p>
        </>
      ) : (
        <p>
          {action.preview.action === 'schedule' ? 'Schedule' : 'Cancel'} the private certificate
          window {action.preview.window.starts_at} to {action.preview.window.ends_at} UTC ·{' '}
          {action.preview.window.reason}.
        </p>
      )}
      <p>
        Reference <code>{preview.id}</code> · Expires {preview.expires_at}.
      </p>
      {preview.state === 'applied' && <p>Confirmed saved. No request was resent.</p>}
      {uncertain && (
        <p role="alert" className="inspection-warning">
          Outcome unknown. Do not resend. Read the same receipt or exact durable record. Missing 404
          or expiry does not prove that no save occurred.
        </p>
      )}
      {!uncertain && preview.state === 'expired' && (
        <p>The unused preview expired. Close it and request a new preview.</p>
      )}
      {canApply && (
        <label htmlFor={input}>
          <input
            type="checkbox"
            id={input}
            checked={confirmed}
            onChange={(event) => setConfirmedPreview(event.target.checked ? preview : null)}
          />{' '}
          I explicitly confirm this private local change.
        </label>
      )}
      <div className="detail-actions">
        <button
          type="button"
          className="button button-primary"
          disabled={!canApply || !confirmed}
          onClick={() => {
            const consent = confirmed
            setConfirmedPreview(null)
            void controller.apply(consent)
          }}
        >
          Apply once
        </button>
        <button
          type="button"
          className="button button-secondary"
          disabled={busy}
          onClick={() => {
            setConfirmedPreview(null)
            void controller.recheck(false)
          }}
        >
          Read same-session receipt
        </button>
        <button
          type="button"
          className="button button-secondary"
          disabled={busy}
          onClick={() => {
            setConfirmedPreview(null)
            void controller.recheck(true)
          }}
        >
          Read exact durable record
        </button>
        <button
          type="button"
          className="button button-secondary"
          disabled={busy || uncertain}
          onClick={controller.close}
        >
          Close reviewed preview
        </button>
      </div>
      <p className="check-meta">
        Notice request history records up to125/account and12,500Console; maintenance
        history1500/account and25,000Console is shared across fixed policies. Recording is
        incomplete at capacity and never blocks an otherwise permitted notice or maintenance
        cancellation. Restoring sends nothing and restores no consent.
      </p>
    </section>
  )
}
