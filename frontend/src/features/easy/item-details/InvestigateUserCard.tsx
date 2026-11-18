import { Link } from 'react-router-dom'
import type { UserAccessTrace } from '../../../api/user-trace'
import { buildUserTrace } from '../easy-builders'
import { StatusPill } from '../easy-kit'
import { typeBadgeStyle } from '../type-badge'
import { UserCombobox } from './UserCombobox'

/**
 * "Investigate against a user" card: pick a user, see the verdict for them
 * (all OK or not), every item's reach, and the first cut. Nothing here
 * changes sharing — it only traces where the flow cuts.
 */
export function InvestigateUserCard({
  traceUsername,
  onSelectUser,
  trace,
  traceState,
  traceError,
  onRetryTrace,
}: {
  traceUsername: string
  onSelectUser: (username: string) => void
  trace: UserAccessTrace | undefined
  traceState: 'idle' | 'loading' | 'error' | 'ready'
  traceError: Error | null
  /** Re-runs the user trace after a failed one. */
  onRetryTrace: () => void
}) {
  const view = trace ? buildUserTrace(trace) : null
  return (
    <section className="easy-card" aria-label="Investigate against a user">
      <h2>Investigate against a user</h2>
      <UserCombobox
        selectedUsername={traceUsername}
        onSelect={onSelectUser}
        disabled={traceState === 'loading'}
      />
      {traceUsername === '' ? <p>Pick a user to trace sharing for them.</p> : null}
      {traceState === 'loading' ? (
        <div
          className="easy-skeleton easy-skeleton-rows"
          aria-busy="true"
          aria-label="Loading trace"
        />
      ) : null}
      {traceState === 'error' ? (
        <div>
          <p className="easy-error">
            The trace could not be loaded{traceError ? `: ${traceError.message}` : '.'}
          </p>
          <p>
            <button
              type="button"
              className="easy-button easy-button-secondary"
              onClick={onRetryTrace}
            >
              Try again
            </button>
          </p>
        </div>
      ) : null}
      {view ? (
        <>
          <p aria-live="polite">
            {view.verdict === 'blocked' ? (
              <StatusPill status="broken" label="✕ Not all OK" />
            ) : view.verdict === 'can_reach' ? (
              <StatusPill status="ok" label="✓ Sharing matches" />
            ) : (
              <StatusPill status="unknown" label="○ Incomplete" />
            )}{' '}
            {trace?.subject?.group_count !== null && trace?.subject
              ? ` · member of ${trace.subject.group_count} ${trace.subject.group_count === 1 ? 'group' : 'groups'}`
              : ''}
          </p>
          <ul className="easy-trace-rows">
            {view.rows.map((row) => (
              <li
                key={row.key}
                className={row.isCut ? 'easy-trace-row easy-trace-cut' : 'easy-trace-row'}
              >
                <span
                  className={
                    row.status === 'ok'
                      ? 'easy-trace-mark easy-trace-ok'
                      : row.status === 'broken'
                        ? 'easy-trace-mark easy-trace-broken'
                        : 'easy-trace-mark easy-trace-unknown'
                  }
                >
                  {row.status === 'ok' ? '✓' : row.status === 'broken' ? '✕' : '○'}
                </span>
                <span>
                  {row.isCut ? 'First cut: ' : ''}
                  {row.to ? <Link to={row.to}>{row.title}</Link> : row.title}
                  {row.itemType ? ` — ${typeBadgeStyle(row.itemType).label}` : ''}
                </span>
                <span>
                  {row.status === 'ok'
                    ? 'can reach'
                    : row.status === 'broken'
                      ? 'cannot reach'
                      : 'reach unknown'}
                </span>
              </li>
            ))}
          </ul>
          {view.cutTitle ? (
            <p className="easy-detail-verdict">
              First cut: {view.cutTitle} — {view.rows.find((row) => row.isCut)?.nextStep ?? ''}
            </p>
          ) : null}
          {view.verdict === 'blocked' ? (
            <p>
              <Link className="easy-button easy-button-navy" to={view.fixTo}>
                Fix sharing for this item →
              </Link>
            </p>
          ) : null}
          {view.limitations.length > 0 ? (
            <ul className="easy-limitations">
              {view.limitations.map((note) => (
                <li key={note}>{note}</li>
              ))}
            </ul>
          ) : null}
        </>
      ) : null}
    </section>
  )
}
