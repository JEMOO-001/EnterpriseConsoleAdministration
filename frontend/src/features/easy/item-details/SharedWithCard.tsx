import { Link } from 'react-router-dom'
import { StatusPill } from '../easy-kit'
import type { SharedWithModel } from './shared-with-model'

/**
 * "Shared with" card: the groups this item is shared with — owner, member
 * count, and whether the signed-in user belongs — plus the audience line
 * and a link to change sharing. A group the Console could not describe
 * still appears by title, with dashes for the unknown facts.
 */
export function SharedWithCard({
  model,
  state,
  itemId,
}: {
  model: SharedWithModel | undefined
  state: 'loading' | 'error' | 'ready'
  itemId: string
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
        <p className="easy-error">The sharing groups could not be loaded.</p>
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
                    <StatusPill status="ok" label="● Group" />
                  </span>
                  <span>
                    Owner: {row.owner ?? '—'} ·{' '}
                    {row.memberCount === null
                      ? 'member count unknown'
                      : `${row.memberCount} ${row.memberCount === 1 ? 'member' : 'members'}`}
                    {row.isMember ? ' · You are a member' : ''}
                  </span>
                </li>
              ))}
            </ul>
          )}
          <p>{model.audience}.</p>
          <Link className="easy-detail-link" to={`/sharing?item=${itemId}`}>
            Change sharing →
          </Link>
        </>
      ) : null}
    </section>
  )
}
