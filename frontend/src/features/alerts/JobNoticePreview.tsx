import { useId, useState } from 'react'
import type { JobNoticesController, JobNoticeAction } from './job-notices-controller'
import { jobKindNames } from '../../api/job-failures'

export function JobNoticePreview({
  action,
  controller,
  busy,
  uncertain,
}: {
  action: JobNoticeAction
  controller: JobNoticesController
  busy: boolean
  uncertain: boolean
}) {
  const checkbox = useId(),
    [confirmed, setConfirmed] = useState(false),
    preview = action.preview
  return (
    <section className="operations-record" aria-labelledby={checkbox + '-heading'}>
      <h3 id={checkbox + '-heading'}>
        {action.family === 'notice'
          ? 'Confirm a private job notice'
          : 'Confirm job notification maintenance'}
      </h3>
      <p>
        Reference <code>{preview.id}</code> · Expires{' '}
        {new Date(preview.expires_at).toLocaleString()}
      </p>
      {action.family === 'notice' ? (
        <>
          <p>
            {jobKindNames[action.preview.job.kind]} · Job <code>{action.preview.job.id}</code>
          </p>
          <p>
            {action.preview.suppressed
              ? 'Save this historical job failure without a new inbox entry during its recorded maintenance window.'
              : 'Save this historical job failure and one private in-app entry. No external message or job retry is sent.'}
          </p>
          <p>
            Current component health and a shared cause remain unassessed. Trace evidence:{' '}
            {action.preview.job.trace_evidence.replaceAll('_', ' ')}.
          </p>
          {action.preview.maintenance_window_id && (
            <p>
              Suppression window <code>{action.preview.maintenance_window_id}</code>
            </p>
          )}
        </>
      ) : (
        <p>
          {action.preview.action === 'schedule' ? 'Schedule' : 'Cancel'} maintenance for{' '}
          {action.preview.probe}: {action.preview.window.starts_at} to{' '}
          {action.preview.window.ends_at} · {action.preview.window.reason.replaceAll('_', ' ')}.
          This applies only to new notices for this job kind; saved failures remain recorded.
        </p>
      )}
      {preview.state === 'applied' ? (
        <p role="status">
          Confirmed saved {action.family === 'notice' ? 'notice' : 'maintenance action'}. Read
          current policy separately.
        </p>
      ) : (
        <>
          {uncertain && (
            <p className="inspection-warning">
              The save outcome remains unknown. A missing, pending or expired receipt does not prove
              it was not saved. Inspect this exact receipt or durable record; the action will not be
              resent.
            </p>
          )}
          {!uncertain && preview.state === 'preview' && (
            <form
              onSubmit={(event) => {
                event.preventDefault()
                if (confirmed && !busy) {
                  setConfirmed(false)
                  void controller.apply(true)
                }
              }}
            >
              <label htmlFor={checkbox}>
                <input
                  id={checkbox}
                  type="checkbox"
                  checked={confirmed}
                  disabled={busy}
                  onChange={(event) => setConfirmed(event.target.checked)}
                />
                I confirm this exact local action and its notification effect.
              </label>
              <button type="submit" className="button button-primary" disabled={busy || !confirmed}>
                Confirm and save once
              </button>
            </form>
          )}
          {preview.state === 'expired' && !uncertain && (
            <p>
              This unused preview expired. Close it and read policy before creating a new preview.
            </p>
          )}
        </>
      )}
      <div className="detail-actions">
        <button
          type="button"
          className="button button-secondary"
          disabled={busy}
          onClick={() => void controller.receipt()}
        >
          Check exact receipt
        </button>
        <button
          type="button"
          className="button button-secondary"
          disabled={busy}
          onClick={() => void controller.recover()}
        >
          Check durable saved record
        </button>
        {!uncertain && (
          <button
            type="button"
            className="button button-secondary"
            disabled={busy}
            onClick={() => controller.close()}
          >
            Close this view
          </button>
        )}
      </div>
      {action.family === 'notice' && (
        <p className="check-meta">
          Original request history is limited to 1,250 entries per account and 12,500 across the
          Console. Valid saves continue at that limit without a new history entry. Keep this exact
          reference; missing history never proves noncommit.
        </p>
      )}
      <p className="check-meta">
        Keep this reference for later recovery. The current selection and unknown-outcome lock are
        held on this page; a reload does not prove whether a request committed. New accepted job
        notice requests can also be found in the earlier-request journal. Job maintenance is not
        included in that journal; use the separate job maintenance request history instead.
        Maintenance history is shared with endpoint maintenance: up to 1,500 entries per account and
        25,000 across the Console. Scheduling and cancellation remain available at that limit
        without new history entries. Missing history never proves a change was not saved.
      </p>
    </section>
  )
}
