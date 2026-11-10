import { useState } from 'react'
import type { IncidentPreview as Preview } from '../../api/incidents'
import type { IncidentsController } from './incidents-controller'
import { IncidentMembers } from './IncidentMembers'

export function IncidentPreview({
  preview,
  busy,
  uncertain,
  controller,
}: {
  preview: Preview
  busy: boolean
  uncertain: boolean
  controller: IncidentsController
}) {
  const [confirmed, setConfirmed] = useState(false)
  return (
    <section className="operations-record" aria-labelledby="incident-preview-heading">
      <h3 id="incident-preview-heading">Incident {preview.action} preview</h3>
      <p>
        <strong>{preview.title}</strong> · Incident <bdi>{preview.incident_id}</bdi> · Revision{' '}
        {preview.revision} → {preview.revision + 1}.
      </p>
      {preview.note && <p style={{ whiteSpace: 'pre-wrap' }}>{preview.note}</p>}
      <IncidentMembers members={preview.members} />
      <p>
        Grouping and notes are operator assertions. Operator resolution changes only this incident;
        underlying health alerts, evidence and notifications stay unchanged. No shared cause is
        established.
      </p>
      <p>Expires {new Date(preview.expires_at).toLocaleString()}.</p>
      {preview.state === 'preview' && !uncertain && (
        <>
          <label>
            <input
              type="checkbox"
              checked={confirmed}
              disabled={busy}
              onChange={(event) => setConfirmed(event.target.checked)}
            />{' '}
            I reviewed this exact grouping or note and confirm this local incident change.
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
              Confirm incident change
            </button>
          </div>
        </>
      )}
      {uncertain && (
        <p role="status">
          The earlier outcome is unknown. Inspect its receipt or exact durable record. A missing
          receipt does not authorize sending the change again.
        </p>
      )}
      {preview.result && (
        <p role="status">
          Operator change recorded at {new Date(preview.result.changed_at).toLocaleString()}. Load
          records to recheck the current incident.
        </p>
      )}
      {preview.state === 'expired' && !uncertain && (
        <p>This preview expired. Close it and preview again.</p>
      )}
      <p className="check-meta">
        Change reference: <bdi>{preview.id}</bdi>. Request history holds up to 12,500 entries per
        account and 125,000 across the Console. Creation, notes and operator closing remain
        available at that limit without new history entries. Missing history never proves that a
        change was not saved.
      </p>
      <div className="detail-actions">
        <button
          className="button button-secondary"
          disabled={busy}
          onClick={() => void controller.receipt()}
        >
          Inspect incident receipt
        </button>
        <button
          className="button button-secondary"
          disabled={busy}
          onClick={() => void controller.record()}
        >
          Inspect exact incident record
        </button>
        <button
          className="button button-secondary"
          disabled={busy || uncertain}
          onClick={() => controller.discard()}
        >
          Close incident preview
        </button>
      </div>
    </section>
  )
}
