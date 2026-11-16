import { useQuery } from '@tanstack/react-query'
import { Link, useSearchParams } from 'react-router-dom'
import { validItemId } from '../../api/content'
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
import {
  accessSelection,
  canInvestigateAudience,
  publicAccessSelection,
  readAccessForAudience,
  resolveAccessAudience,
} from './audience'

export function AccessPage() {
  const session = useConsoleSession()
  const [params, setParams] = useSearchParams()
  const id = (params.get('item') ?? '').toLowerCase()
  const audience = resolveAccessAudience(params, session.status)
  const username = audience.username
  const ready = canInvestigateAudience(audience)
  const valid = validItemId(id)
  const query = useQuery({
    queryKey: ['access', session.status?.context_id, id, audience.kind, username],
    queryFn: ({ signal }) => readAccessForAudience(id, audience, signal),
    enabled: valid && ready && session.canRead,
    retry: false,
    staleTime: 30_000,
  })
  function inspect(item: string, user: string) {
    const next = accessSelection(item, user, audience)
    const selected = resolveAccessAudience(next, session.status)
    if (item === id && selected.kind === audience.kind && selected.username === username) {
      if (validItemId(item) && ready && session.canRead) void query.refetch()
    } else setParams(next)
  }
  return (
    <>
      <PageHeading
        title="Access investigation"
        description="Choose a user and an item to see where access needs attention."
      />
      <details className="picker-disclosure" open={!ready ? true : undefined}>
        <summary>
          User:{' '}
          <bdi>
            {username ||
              (audience.kind === 'public' ? 'Public audience (advanced)' : 'Choose a user')}
          </bdi>{' '}
          · Change audience
        </summary>
        <UserPicker
          username={username}
          publicSelected={audience.kind === 'public'}
          busy={query.isFetching}
          onSelect={(user) => inspect(id, user)}
          onSelectPublic={() => setParams(publicAccessSelection(id))}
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
            Choose a user above, then select an item card to trace their sharing and visible
            dependencies.
          </p>
        </div>
      ) : !valid ? (
        <p role="alert">Enter a valid 32-character item ID.</p>
      ) : audience.kind === 'invalid' ? (
        <p role="alert">{audience.message}</p>
      ) : !ready ? (
        <p role="status">
          {username ? (
            <>
              <bdi>{username}</bdi> is selected.{' '}
            </>
          ) : (
            'Choose a named user to inspect this item. '
          )}
          <Link to="/signin">Sign in</Link> to choose a Portal user and compare reported
          memberships.
        </p>
      ) : (
        <RequestState loading={query.isPending} error={query.error} hasData={Boolean(query.data)} />
      )}
      {query.data && ready && session.canRead ? (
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
              {query.data.limitations.map((note, index) => (
                <li key={`${index}-${note}`}>{note}</li>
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
