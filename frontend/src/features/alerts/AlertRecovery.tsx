import { useState } from 'react'
import type { AlertsController, DismissalReview, UnknownEvaluation } from './alerts-controller'
import { probeName } from './labels'

export function AlertRecovery({
  review,
  busy,
  atCapacity,
  controller,
}: {
  review: DismissalReview | null
  busy: boolean
  atCapacity: boolean
  controller: AlertsController
}) {
  const [acknowledged, setAcknowledged] = useState(false)
  return (
    <div className="operations-evidence">
      <h3>Close this view with the outcome still unknown</h3>
      <p>
        First inspect the receipt and read current local status and latest history. Missing or
        unused receipts do not prove that the earlier request failed or cannot still save.
      </p>
      <button
        className="button button-secondary"
        disabled={busy || atCapacity}
        onClick={() => void controller.inspectForDismissal()}
      >
        Read records before closing
      </button>
      {atCapacity && (
        <p>
          Eight unresolved references are already kept on this page. Inspect this receipt to resolve
          its result; another unknown view cannot be closed here.
        </p>
      )}
      {review && (
        <>
          <p>
            {review.reason === 'missing'
              ? 'The receipt is unavailable.'
              : 'The receipt has no applied result.'}{' '}
            Status read at {new Date(review.statusCheckedAt).toLocaleString()}; latest history read
            at {new Date(review.historyCheckedAt).toLocaleString()}. These separate reads do not
            establish whether the earlier request saved.
          </p>
          <label>
            <input
              type="checkbox"
              checked={acknowledged}
              disabled={busy}
              onChange={(event) => setAcknowledged(event.target.checked)}
            />{' '}
            I understand the earlier result remains unknown. Close only this view and keep its
            reference on this page.
          </label>
          <div className="detail-actions">
            <button
              className="button button-secondary"
              disabled={busy || !acknowledged}
              onClick={() => {
                setAcknowledged(false)
                controller.dismissUnknown(review, acknowledged)
              }}
            >
              Close view — keep outcome unknown
            </button>
          </div>
        </>
      )}
    </div>
  )
}

export function UnresolvedEvaluations({ references }: { references: UnknownEvaluation[] }) {
  if (!references.length) return null
  return (
    <section className="operations-record" aria-labelledby="unknown-evaluations-heading">
      <h2 id="unknown-evaluations-heading">Earlier evaluation outcomes remain unknown</h2>
      <p role="status">
        Closing a view did not resolve these results or change server history. Load current status,
        create a new preview and confirm it separately for any later evaluation. These references
        stay only on this page and clear when you leave or change accounts.
      </p>
      <ul className="reference-list">
        {references.map((reference) => (
          <li key={reference.previewId}>
            {probeName[reference.probe]} · Preview <bdi>{reference.previewId}</bdi> · Revision{' '}
            {reference.revision} · Saved job <bdi>{reference.anchorId}</bdi> · Outcome unknown
          </li>
        ))}
      </ul>
    </section>
  )
}
