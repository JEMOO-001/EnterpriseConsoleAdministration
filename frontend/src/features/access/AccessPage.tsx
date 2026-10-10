import { useQuery } from '@tanstack/react-query'
import { useSearchParams } from 'react-router-dom'
import { contentApi, validItemId } from '../../api/content'
import { PageHeading } from '../../components/PageHeading'
import { RequestState } from '../../components/RequestState'
import { ScopeNotice } from '../content/ScopeNotice'
import { InspectionForm } from '../dependencies/InspectionForm'
import { AccessTrace } from './AccessTrace'
import { AccessSubjectEvidence } from './AccessSubjectEvidence'
import { useConsoleSession } from '../auth/session-context'
import { ItemPicker } from '../content/ItemPicker'
import { UserPicker } from './UserPicker'
import { AccessGuidance } from './AccessGuidance'
import { AccessOverview } from './AccessOverview'

export function AccessPage() {
  const session = useConsoleSession()
  const [params, setParams] = useSearchParams()
  const id = (params.get('item') ?? '').toLowerCase()
  const username = params.get('username') ?? ''
  const valid = validItemId(id)
  const query = useQuery({
    queryKey: ['access', session.status?.context_id, id, username],
    queryFn: ({ signal }) => contentApi.access(id, username, signal),
    enabled: valid && session.canRead,
    retry: false,
    staleTime: 0,
  })
  function inspect(item: string, user: string) {
    if (item === id && user === username) {
      if (validItemId(item)) void query.refetch()
    } else setParams(user ? { item, username: user } : { item })
  }
  return (
    <>
      <PageHeading
        title="Access investigation"
        description="Choose a user and an item to see where access needs attention."
      />
      <details className="picker-disclosure" open={!valid && !username ? true : undefined}>
        <summary>
          User: <bdi>{username || 'Public audience'}</bdi> · Change audience
        </summary>
        <UserPicker
          username={username}
          busy={query.isFetching}
          onSelect={(user) => inspect(id, user)}
        />
      </details>
      <details className="picker-disclosure" open={!valid ? true : undefined}>
        <summary>{valid ? 'Browse another item' : 'Browse items to investigate'}</summary>
        <ItemPicker
          busy={query.isFetching}
          actionLabel="Investigate access"
          onSelect={(item) => inspect(item, username)}
        />
      </details>
      <details className="picker-disclosure">
        <summary>Advanced: inspect a known item ID or username</summary>
        <InspectionForm
          key={`${id}-${username}`}
          itemId={id}
          username={username}
          includeUser
          busy={query.isFetching}
          onInspect={inspect}
        />
      </details>
      {!id ? (
        <div className="empty-state">
          <h2>Trace the intended audience</h2>
          <p>
            Choose an audience above, then select an item card to trace its sharing and visible
            dependencies.
          </p>
        </div>
      ) : !valid ? (
        <p role="alert">Enter a valid 32-character item ID.</p>
      ) : (
        <RequestState loading={query.isPending} error={query.error} hasData={Boolean(query.data)} />
      )}
      {query.data ? (
        <>
          <ScopeNotice scope={query.data.scope} compact />
          <AccessOverview report={query.data} />
          <AccessTrace report={query.data} />
          {query.data.subject ? (
            <details className="picker-disclosure">
              <summary>User details & memberships</summary>
              <AccessSubjectEvidence subject={query.data.subject} />
            </details>
          ) : null}
          <details className="picker-disclosure">
            <summary>What this check covers</summary>
            <ul>
              {query.data.limitations.map((note) => (
                <li key={note}>{note}</li>
              ))}
            </ul>
          </details>
          <p className="check-meta">
            Inspected {new Date(query.data.checked_at).toLocaleString()} · No sharing or permissions
            were changed.
          </p>
        </>
      ) : null}
      <details className="picker-disclosure">
        <summary>Help with viewing, editing and changing access</summary>
        <AccessGuidance />
      </details>
    </>
  )
}
