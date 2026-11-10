import { useId, useState } from 'react'
import type { NoticeArchivePreview as Preview } from '../../api/notice-archive-contract'
import { noticeLabel } from './labels'
import type { NoticeArchivesController } from './notice-archives-controller'

export function NoticeArchivePreview({
  preview,
  controller,
  busy,
  uncertain,
}: {
  preview: Preview
  controller: NoticeArchivesController
  busy: boolean
  uncertain: boolean
}) {
  const checkbox = useId(),
    [confirmed, setConfirmed] = useState(false)
  return (
    <section className="operations-record" aria-labelledby={checkbox + '-heading'}>
      <h3 id={checkbox + '-heading'}>Confirm notice archive</h3>
      <p>
        Reference <code>{preview.id}</code> · Expires{' '}
        {new Date(preview.expires_at).toLocaleString()}
      </p>
      <p>
        Move {preview.records.length} selected notices from recent to archived. Their saved
        evidence, original references and dedupe remain. This does not settle an alert, establish
        health, recall a notification, delete content or create a backup.
      </p>
      <p>
        Recent {preview.before.recent_count} →{' '}
        {preview.before.recent_count - preview.records.length} · Archived{' '}
        {preview.before.archived_count} → {preview.before.archived_count + preview.records.length} ·
        Lifetime saved {preview.before.notice_count}, unchanged.
      </p>
      <ul className="reference-list">
        {preview.records.map((record) => (
          <li key={record.id}>
            <strong>{noticeLabel(record)}</strong>
            <code>{record.id}</code>
            <span>
              Notice saved {new Date(record.result!.evaluated_at).toLocaleString()} ·
              {record.result!.suppressed ? 'In-app entry suppressed' : 'In-app entry recorded'}
            </span>
            {'source' in record && (
              <span>
                Observed {record.source.evidence.observed_at} · Valid from{' '}
                {record.source.evidence.valid_from} to {record.source.evidence.valid_until}. These
                are historical leaf dates.
              </span>
            )}
            {'job' in record && (
              <span>
                Job finished {record.job.finished_at} · Trace evidence{' '}
                {record.job.trace_evidence.replaceAll('_', ' ')}. A failed job does not establish
                component health or cause.
              </span>
            )}
          </li>
        ))}
      </ul>
      <p className="check-meta">
        Archive is bounded to 1,000 notices per account and notice type. Up to 10,000 original
        notices of each type remain across the Console, so global capacity can still refuse new
        saves. No move-back-to-recent action is provided.
      </p>
      {preview.state === 'applied' ? (
        <p role="status">Archive confirmed saved. Reload counts and notice lists separately.</p>
      ) : (
        <>
          {uncertain && (
            <p className="inspection-warning">
              The archive outcome remains unknown. Check this exact receipt or durable record.
              Missing, pending or expired evidence never proves noncommit; this action will not be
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
                I confirm this exact selection and archive effect.
              </label>
              <button type="submit" className="button button-primary" disabled={busy || !confirmed}>
                Confirm and archive once
              </button>
            </form>
          )}
          {preview.state === 'expired' && !uncertain && (
            <p>This unused preview expired. Close it, reload counts and create a new preview.</p>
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
          Check durable archive record
        </button>
        {!uncertain && (
          <button
            type="button"
            className="button button-secondary"
            disabled={busy}
            onClick={controller.close}
          >
            Close this view
          </button>
        )}
      </div>
      <p className="check-meta">
        Keep the original reference. Request history is limited to 2,500 entries per account and
        25,000 across both notice types. Archives remain available at that recording limit without a
        new history entry. Missing history never proves a save did not happen. No confirmation is
        restored by status checks.
      </p>
    </section>
  )
}
