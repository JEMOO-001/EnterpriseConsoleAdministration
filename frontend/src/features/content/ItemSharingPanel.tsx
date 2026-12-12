import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import { RequestState } from '../../components/RequestState'
import { useConsoleSession } from '../auth/session-context'
import { itemSharingQuery, settledItemSharing } from './item-sharing-query'
import { SharingBadge } from './SharingBadge'

export function ItemSharingPanel({ itemId }: { itemId: string }) {
  const session = useConsoleSession()
  const signedIn = session.canRead && session.status?.state === 'authenticated'
  const query = useQuery(itemSharingQuery(session.status?.context_id, itemId, signedIn))
  const reading = query.fetchStatus !== 'idle'
  const report = settledItemSharing(query, signedIn)
  return (
    <section className="settings-section" aria-labelledby="item-group-sharing-title">
      <h2 id="item-group-sharing-title">Group sharing</h2>
      <p className="muted">Groups reported for this item to your signed-in account.</p>
      {signedIn ? (
        <>
          <button
            className="button button-secondary"
            disabled={reading}
            onClick={() => void query.refetch()}
          >
            {reading ? 'Reading groups…' : 'Refresh group sharing'}
          </button>
          <RequestState loading={reading} error={query.error} />
          {report ? (
            <>
              <p>
                Highest observed sharing level: <SharingBadge sharing={report.sharing} />
              </p>
              {report.group_evidence === 'unavailable' ? (
                <p>
                  Group sharing could not be verified. This does not mean the item has no shared
                  groups.
                </p>
              ) : report.groups.length ? (
                <ul className="reference-list">
                  {report.groups.map((group) => (
                    <li key={group.id}>
                      <Link to={`/groups/${group.id}`}>
                        <bdi>{group.title}</bdi>
                      </Link>
                    </li>
                  ))}
                </ul>
              ) : (
                <p>
                  No shared groups were reported to your account. Hidden groups have not been ruled
                  out.
                </p>
              )}
              {report.groups_truncated ? (
                <p>Showing the first 100 reported groups; more may exist.</p>
              ) : null}
              <ul className="inspection-notes">
                {report.limitations.map((note, index) => (
                  <li key={`${index}-${note}`}>{note}</li>
                ))}
              </ul>
              <p className="muted">
                {report.scope} · Read {new Date(report.checked_at).toLocaleString()}
              </p>
            </>
          ) : null}
        </>
      ) : (
        <p>Sign in to Portal to read the item’s reported group sharing.</p>
      )}
    </section>
  )
}
