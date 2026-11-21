import { Link } from 'react-router-dom'
import type { UserAccessTrace } from '../../../api/user-trace'
import { buildUserTrace, collapseLimitations, shortRecommendation } from '../easy-builders'
import { StatusPill } from '../easy-kit'
import { typeBadgeStyle } from '../type-badge'
import { UserCombobox } from './UserCombobox'

/**
 * "Investigate against a user" card: pick a user, see the verdict for them
 * (all OK or not), every item's reach in a fixed-column table, and one
 * plain-language recommendation for the blocked step. Nothing here changes
 * sharing — it only traces where the flow cuts. The "Fix sharing" action
 * goes to the same Sharing screen as "Change sharing" in the card beside
 * it, and uses the same button style.
 */
const resultWords = {
  ok: 'Responding',
  broken: 'Blocked',
  // A trace row that was never checked reads "Not checked", not
  // "Unknown": it is neither OK nor an issue, the Console simply
  // never contacted that address.
  unknown: 'Not checked',
  // A trace row is never "check"; map it to Not checked rather than inventing a fourth state.
  check: 'Not checked',
} as const

export function InvestigateUserCard({
  traceUsername,
  onSelectUser,
  trace,
  traceState,
  traceError,
  onRetryTrace,
  isAdmin,
  urlToItemId,
}: {
  traceUsername: string
  onSelectUser: (username: string) => void
  trace: UserAccessTrace | undefined
  traceState: 'idle' | 'loading' | 'error' | 'ready'
  traceError: Error | null
  /** Re-runs the user trace after a failed one. */
  onRetryTrace: () => void
  /** True when the traced user is a Portal Administrator, null when
      that was not established. */
  isAdmin?: boolean | null
  /** Service URL → Portal item id, from buildUrlToItemId(report). */
  urlToItemId?: Map<string, string>
}) {
  const view = trace ? buildUserTrace(trace, { isAdmin, urlToItemId }) : null
  const cutRow = view?.rows.find((row) => row.isCut)
  const limitationNote = view ? collapseLimitations(view.limitations) : null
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
            {view.adminOverride ? (
              <StatusPill status="ok" label={`✓ Can reach — Portal Administrator`} />
            ) : view.verdict === 'blocked' ? (
              <StatusPill status="broken" label={`✕ Blocked for ${traceUsername}`} />
            ) : view.verdict === 'can_reach' ? (
              <StatusPill status="ok" label="✓ Sharing matches" />
            ) : (
              <StatusPill status="unknown" label="○ Incomplete" />
            )}
          </p>
          {view.adminNote ? <p className="easy-detail-note">{view.adminNote}</p> : null}
          {trace?.subject?.group_count !== null && trace?.subject ? (
            <p className="easy-trace-meta">
              {traceUsername} · member of {trace.subject.group_count}{' '}
              {trace.subject.group_count === 1 ? 'group' : 'groups'}
            </p>
          ) : null}
          <table className="easy-trace-table">
            <thead>
              <tr>
                <th scope="col">Item</th>
                <th scope="col">Type</th>
                <th scope="col">Result</th>
              </tr>
            </thead>
            <tbody>
              {view.rows.map((row) => (
                <tr key={row.key} className={row.isCut ? 'easy-trace-cut' : undefined}>
                  <td title={row.fullTitle}>
                    {row.to ? <Link to={row.to}>{row.title}</Link> : row.title}
                    {row.isCut ? <span className="easy-trace-cut-badge">Blocked here</span> : null}
                  </td>
                  <td>{row.itemType ? typeBadgeStyle(row.itemType).label : '—'}</td>
                  <td>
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
                    </span>{' '}
                    {resultWords[row.status]}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {cutRow?.nextStep ? (
            <p
              className="easy-detail-recommendation"
              title={`Suggested by the trace: ${cutRow.nextStep}`}
            >
              Recommendation:{' '}
              {view.cutKind === 'url'
                ? // The flow cuts at a service address that did not
                  // answer: the fix is the service itself, not sharing.
                  // The backend's next step for that row says the same.
                  cutRow.nextStep
                : shortRecommendation(traceUsername, view.rows[0]?.fullTitle ?? 'this item')}
            </p>
          ) : null}
          {limitationNote ? <p className="easy-detail-note">{limitationNote}</p> : null}
        </>
      ) : null}
    </section>
  )
}
