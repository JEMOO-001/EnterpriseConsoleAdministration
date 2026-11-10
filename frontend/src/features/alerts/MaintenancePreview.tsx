import { useState } from 'react'
import type { MaintenancePreview as Preview } from '../../api/alerts'
import type { AlertsController } from './alerts-controller'
import { probeName } from './labels'

export function MaintenancePreview({
  preview,
  busy,
  uncertain,
  controller,
}: {
  preview: Preview
  busy: boolean
  uncertain: boolean
  controller: AlertsController
}) {
  const [confirmed, setConfirmed] = useState(false)
  return (
    <section className="operations-record" aria-labelledby="maintenance-preview-heading">
      <h2 id="maintenance-preview-heading">
        Maintenance {preview.action} preview — {probeName[preview.probe]}
      </h2>
      <p>
        Window <bdi>{preview.window.id}</bdi>: {preview.window.starts_at} to{' '}
        {preview.window.ends_at} (UTC). Reason: {preview.window.reason.replaceAll('_', ' ')}.
      </p>
      <p>
        {preview.action === 'schedule'
          ? 'Suppress only new in-app opening/recovery entries during explicit evaluation inside this window.'
          : 'Stop future suppression from this window. Previously suppressed entries are not sent later.'}{' '}
        Alert state and historical evidence are unchanged by this configuration action.
      </p>
      <p>
        Configuration revision {preview.maintenance_revision} → {preview.maintenance_revision + 1}.
        Preview expires {new Date(preview.expires_at).toLocaleString()}.
      </p>
      {preview.state === 'preview' && !uncertain && (
        <>
          <label>
            <input
              type="checkbox"
              checked={confirmed}
              disabled={busy}
              onChange={(event) => setConfirmed(event.target.checked)}
            />{' '}
            I reviewed this window and confirm this local maintenance change.
          </label>
          <div className="detail-actions">
            <button
              className="button button-primary"
              disabled={busy || !confirmed}
              onClick={() => {
                setConfirmed(false)
                void controller.applyMaintenance()
              }}
            >
              Confirm maintenance change
            </button>
          </div>
        </>
      )}
      {uncertain && (
        <p role="status">
          The outcome remains unknown. Inspect the receipt or exact durable record. A missing
          receipt does not permit sending this change again.
        </p>
      )}
      {preview.result && (
        <p role="status">
          Maintenance change recorded at {preview.result.changed_at}. Load local status to recheck
          the current configuration.
        </p>
      )}
      {preview.state === 'expired' && !uncertain && (
        <p>This preview expired. Close it and create a new preview.</p>
      )}
      <p className="check-meta">
        Maintenance reference: <bdi>{preview.id}</bdi>. Recorded requests can be inspected below.
        History holds up to 1,500 entries per account and 25,000 across the Console, shared with job
        maintenance. At capacity this change can still save without a new history entry. Missing
        history never proves that a change was not saved.
      </p>
      <div className="detail-actions">
        <button
          className="button button-secondary"
          disabled={busy}
          onClick={() => void controller.maintenanceReceipt()}
        >
          Inspect maintenance receipt
        </button>
        <button
          className="button button-secondary"
          disabled={busy}
          onClick={() => void controller.maintenanceRecord()}
        >
          Inspect exact maintenance record
        </button>
        <button
          className="button button-secondary"
          disabled={busy || uncertain}
          onClick={() => controller.discard()}
        >
          Close maintenance preview
        </button>
      </div>
    </section>
  )
}
