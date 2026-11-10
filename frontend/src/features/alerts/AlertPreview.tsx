import { useState } from 'react'
import type { Preview } from '../../api/alerts'
import type { AlertsController, DismissalReview } from './alerts-controller'
import { AlertRecovery } from './AlertRecovery'
import { EvidenceList } from './AlertHistory'
import { probeName } from './labels'

export function AlertPreview({
  preview,
  busy,
  uncertain,
  recovery,
  unresolvedCount,
  controller,
}: {
  preview: Preview
  busy: boolean
  uncertain: boolean
  recovery: DismissalReview | null
  unresolvedCount: number
  controller: AlertsController
}) {
  const [confirmed, setConfirmed] = useState(false)
  return (
    <section className="operations-record" aria-labelledby="alert-preview-heading">
      <h2 id="alert-preview-heading">Evaluation preview — {probeName[preview.probe]}</h2>
      <p className="check-meta">
        Evaluation reference <code>{preview.id}</code>
      </p>
      <p>
        Proposed result: <strong>{preview.proposed}</strong>. Expires{' '}
        {new Date(preview.expires_at).toLocaleString()}.
      </p>
      <p>
        {preview.suppressed
          ? 'The in-app notification will be suppressed by the selected maintenance window. Alert state and evidence are still saved.'
          : 'No maintenance suppression is proposed for this evaluation.'}
      </p>
      <p className="check-meta">
        Request-history tracking is bounded and may be full. Evaluation and recovery remain
        available without a new journal entry; keep this reference. A missing request record never
        proves that a save was absent. Saving is never retried automatically.
      </p>
      <EvidenceList evidence={preview.evidence} />
      {preview.state === 'preview' && !uncertain && (
        <>
          <label>
            <input
              type="checkbox"
              checked={confirmed}
              disabled={busy}
              onChange={(event) => setConfirmed(event.target.checked)}
            />{' '}
            I reviewed these saved observations and confirm this local evaluation.
          </label>
          <div className="detail-actions">
            <button
              className="button button-primary"
              disabled={busy || !confirmed}
              onClick={() => {
                setConfirmed(false)
                void controller.apply()
              }}
            >
              Confirm & save evaluation
            </button>
          </div>
        </>
      )}
      {uncertain && (
        <p role="status">
          The outcome is unknown here. Inspect the receipt before another evaluation; a lost
          response may accompany a saved result.
        </p>
      )}
      {uncertain && (
        <AlertRecovery
          key={recovery?.sequence ?? 'unreviewed'}
          review={recovery}
          busy={busy}
          atCapacity={unresolvedCount >= 8}
          controller={controller}
        />
      )}
      {preview.result && (
        <p role="status">
          Saved result: {preview.result.outcome}. Load current local status to inspect the updated
          alert and inbox.
        </p>
      )}
      {preview.state === 'expired' && !uncertain && (
        <p>This preview expired. Discard it and preview current evidence.</p>
      )}
      <div className="detail-actions">
        <button
          className="button button-secondary"
          disabled={busy}
          onClick={() => void controller.receipt()}
        >
          Inspect receipt
        </button>
        <button
          className="button button-secondary"
          disabled={busy}
          onClick={() => void controller.record()}
        >
          Check durable saved outcome
        </button>
        <button
          className="button button-secondary"
          disabled={busy || uncertain}
          onClick={() => controller.discard()}
        >
          Close preview
        </button>
      </div>
    </section>
  )
}
