import { useState } from 'react'
import type { ReverseBlockedReason, ReverseIndexStatus } from '../../api/reverse-reference-types'
import type { IndexAction, ReverseIndexOutcome } from './reverse-references-controller'

const blocked: Record<ReverseBlockedReason, string> = {
  tie_limit:
    'Too many items share one creation time for Portal search to page through. Items after that point are not indexed.',
  source_cap: 'Your index reached its limit of 20,000 configuration items.',
  edge_cap: 'Your index reached its limit of 100,000 item references.',
}
const outcomes: Record<ReverseIndexOutcome, string> = {
  advanced: 'One search page was indexed. Continue to read the next page.',
  page_partial:
    'This page could not be finished: the batch time budget ended, or some items could not be read because of a temporary Portal timeout or connection failure. Any items completed on this page were saved; Continue retries the rest of the page.',
  finished: 'The search walk reached the end of the results Portal returned.',
  blocked: 'The index stopped at a recorded limit.',
  refreshed:
    'This app or map’s current references replaced its saved references. Look up an item again to see updated results.',
}

function when(value: string) {
  return new Date(value).toLocaleString()
}

export function ReverseIndexProgress({
  status,
  busy,
  outcome,
  onAction,
}: {
  status: ReverseIndexStatus
  busy: boolean
  outcome: ReverseIndexOutcome | null
  onAction: (action: IndexAction) => void
}) {
  const [confirmed, setConfirmed] = useState(false)
  const run = status.run
  if (!run)
    return (
      <div>
        <p>
          You have no private reverse-reference index yet. Building it reads Portal search results
          visible to you, {status.page_size} configuration items per explicit step.
        </p>
        <button
          className="button button-primary"
          type="button"
          disabled={busy}
          onClick={() => onAction('start')}
        >
          Start my index
        </button>
      </div>
    )
  const sources = run.sources
  return (
    <div>
      <p role="status">
        <strong>
          {run.status === 'walking'
            ? 'Index in progress'
            : run.status === 'walk_finished'
              ? 'Search walk finished'
              : 'Index stopped'}
        </strong>
        {' · '}
        {sources.parsed.toLocaleString()} read, {sources.limited.toLocaleString()} partly read,{' '}
        {sources.unsupported.toLocaleString()} unsupported, {sources.unreadable.toLocaleString()}{' '}
        unreadable · {run.edges.toLocaleString()} item references · {run.pages_completed} pages
      </p>
      <p className="check-meta">
        Started {when(run.started_at)} · Last saved {when(run.updated_at)}
        {run.finished_at ? ` · Walk finished ${when(run.finished_at)}` : ''}. These are your saved
        observations, not current visibility or a count of all organization content.
      </p>
      {run.tie_uncertain ? (
        <p className="muted">
          Some items shared a creation time across pages; Portal does not guarantee their order, so
          one could have been missed.
        </p>
      ) : null}
      {outcome ? <p role="status">{outcomes[outcome]}</p> : null}
      {run.blocked_reason ? (
        <p role="alert">
          {blocked[run.blocked_reason]} Rebuild or delete your index to start again.
        </p>
      ) : (
        <button
          className="button button-primary"
          type="button"
          disabled={busy}
          onClick={() => onAction('continue')}
        >
          {run.status === 'walk_finished' ? 'Check for newly created items' : 'Index next page'}
        </button>
      )}
      <details className="picker-disclosure">
        <summary>Rebuild or delete my index</summary>
        <label>
          <input
            type="checkbox"
            checked={confirmed}
            onChange={(event) => setConfirmed(event.target.checked)}
          />{' '}
          I understand this removes my saved index for this Portal account.
        </label>
        <div className="detail-actions">
          <button
            className="button button-secondary"
            type="button"
            disabled={busy || !confirmed}
            onClick={() => {
              setConfirmed(false)
              onAction('rebuild')
            }}
          >
            Rebuild from the start
          </button>
          <button
            className="button button-secondary"
            type="button"
            disabled={busy || !confirmed}
            onClick={() => {
              setConfirmed(false)
              onAction('delete')
            }}
          >
            Delete my index
          </button>
        </div>
      </details>
    </div>
  )
}
