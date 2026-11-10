import { useState } from 'react'
import type { ArchivePreview } from '../../api/alerts'
import type { AlertsController } from './alerts-controller'
import { probeName } from './labels'

export function AlertArchivePreview({
  preview,
  busy,
  uncertain,
  controller,
}: {
  preview: ArchivePreview
  busy: boolean
  uncertain: boolean
  controller: AlertsController
}) {
  const [confirmed, setConfirmed] = useState(false)
  return (
    <section className="operations-record" aria-labelledby="alert-archive-heading">
      <h2 id="alert-archive-heading">Archive preview — {probeName[preview.probe]}</h2>
      <p>
        Move {preview.event_ids.length} older evaluations to private archived history. Their
        contents stay unchanged. The active opening and latest processed evaluation stay in recent
        history. This does not recover an alert or create a backup.
      </p>
      <p>
        Recent: {preview.retained_evaluations} →{' '}
        {preview.retained_evaluations - preview.event_ids.length}. Archived:{' '}
        {preview.archived_evaluations} → {preview.archived_evaluations + preview.event_ids.length}.
        Expires {new Date(preview.expires_at).toLocaleString()}.
      </p>
      <details>
        <summary>Review selected evaluation IDs</summary>
        <ul className="reference-list">
          {preview.event_ids.map((id) => (
            <li key={id}>
              <bdi>{id}</bdi>
            </li>
          ))}
        </ul>
      </details>
      {preview.state === 'preview' && !uncertain && (
        <>
          <label>
            <input
              type="checkbox"
              checked={confirmed}
              disabled={busy}
              onChange={(event) => setConfirmed(event.target.checked)}
            />{' '}
            I reviewed this selection and confirm moving these records to archived history.
          </label>
          <div className="detail-actions">
            <button
              className="button button-primary"
              disabled={busy || !confirmed}
              onClick={() => {
                setConfirmed(false)
                void controller.applyArchive()
              }}
            >
              Confirm & archive history
            </button>
          </div>
        </>
      )}
      {uncertain && (
        <p role="status">
          The archive outcome is unknown. Inspect its receipt or exact durable record. A missing
          receipt does not prove failure; do not send the archive again.
        </p>
      )}
      {preview.result && (
        <p role="status">
          Archived {preview.result.moved_count} evaluations at{' '}
          {new Date(preview.result.archived_at).toLocaleString()}. Load current local status to
          recheck capacity. No health state was changed.
        </p>
      )}
      {preview.state === 'expired' && !uncertain && (
        <p>This preview expired. Close it and preview again.</p>
      )}
      <p className="check-meta">
        Archive reference: <bdi>{preview.id}</bdi>. Request history holds up to 2,500 entries per
        account and 12,500 across the Console. Archiving remains available at that limit without a
        new history entry. Missing history never proves that an archive was not saved.
      </p>
      <div className="detail-actions">
        <button
          className="button button-secondary"
          disabled={busy}
          onClick={() => void controller.archiveReceipt()}
        >
          Inspect archive receipt
        </button>
        <button
          className="button button-secondary"
          disabled={busy}
          onClick={() => void controller.archiveRecord()}
        >
          Inspect exact archive record
        </button>
        <button
          className="button button-secondary"
          disabled={busy || uncertain}
          onClick={() => controller.discard()}
        >
          Close archive preview
        </button>
      </div>
    </section>
  )
}
