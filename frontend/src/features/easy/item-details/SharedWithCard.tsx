import { Link } from 'react-router-dom'
import type { SharedWithModel } from './shared-with-model'

/**
 * "Shared with" card: the groups this item is shared with — owner, member
 * count, and whether the signed-in user belongs — plus the audience line
 * and a link to change sharing. A group no source could describe still
 * appears by title, but its unknown facts are flagged, not silently dashed:
 * the card says the group details could not be loaded and offers a retry.
 */
export function SharedWithCard({
  model,
  state,
  itemId,
  detailsPending,
  detailsFailed,
  onRetry,
}: {
  model: SharedWithModel | undefined
  state: 'loading' | 'error' | 'ready'
  itemId: string
  /** Group facts are still arriving from the list or per-group detail. */
  detailsPending: boolean
  /** Some groups stayed undescribed after every source was tried. */
  detailsFailed: boolean
  /** Re-runs the sharing report and the group enrichment after a failure. */
  onRetry: () => void
}) {
  return (
    <section className="easy-card" aria-label="Shared with">
      <h2>Shared with</h2>
      {state === 'loading' ? (
        <div
          className="easy-skeleton easy-skeleton-rows"
          aria-busy="true"
          aria-label="Loading groups"
        />
      ) : state === 'error' ? (
        <div>
          <p className="easy-error">The sharing groups could not be loaded.</p>
          <p>
            <button type="button" className="easy-button easy-button-secondary" onClick={onRetry}>
              Try again
            </button>
          </p>
        </div>
      ) : model ? (
        <>
          {model.rows.length === 0 ? (
            <p>Not shared with any group.</p>
          ) : (
            <ul className="easy-shared-list">
              {model.rows.map((row) => (
                <li key={row.id} className="easy-shared-row">
                  <span className="easy-shared-row-head">
                    <strong>{row.title}</strong>
                    {row.isMember ? <span className="easy-nowrap">· You are a member</span> : null}
                  </span>
                  <span>
                    Owner: {row.owner ?? '—'} ·{' '}
                    {row.memberCount === null ? (
                      <span className="easy-nowrap">member count unknown</span>
                    ) : (
                      `${row.memberCount} ${row.memberCount === 1 ? 'member' : 'members'}`
                    )}
                  </span>
                </li>
              ))}
            </ul>
          )}
          {detailsPending ? <p>Loading group details…</p> : null}
          {detailsFailed ? (
            <div>
              <p className="easy-error">Some group details could not be loaded.</p>
              <p>
                <button
                  type="button"
                  className="easy-button easy-button-secondary"
                  onClick={onRetry}
                >
                  Try again
                </button>
              </p>
            </div>
          ) : null}
          <p className="easy-audience">
            <span aria-hidden="true">○</span> {model.audience}.
          </p>
          {/* The card beside this one is much taller; this line uses the
              space for something useful instead of leaving it empty:
              whether the signed-in user can reach the item through
              sharing, which is the fact the Investigate card traces. */}
          <p className="easy-audience">
            {model.rows.some((row) => row.isMember)
              ? 'You are a member of a group this item is shared with, so you can reach it through sharing.'
              : 'You are not a member of any group this item is shared with — that is why the trace below is Blocked.'}
          </p>
          <p>
            <Link className="easy-button easy-button-secondary" to={`/sharing?item=${itemId}`}>
              Change sharing →
            </Link>
          </p>
        </>
      ) : null}
    </section>
  )
}
