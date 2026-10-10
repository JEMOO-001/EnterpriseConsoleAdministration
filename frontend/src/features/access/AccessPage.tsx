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
const verdicts = {
  blocked_by_sharing: 'Observed sharing restricts the audience',
  incomplete: 'Access prerequisites are not fully established',
  sharing_consistent: 'Observed sharing prerequisites are consistent',
}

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
        description="Locate sharing restrictions and missing evidence along application dependencies."
      />
      <UserPicker
        username={username}
        busy={query.isFetching}
        onSelect={(user) => inspect(id, user)}
      />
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
      <AccessGuidance />
      {query.data ? (
        <>
          <ScopeNotice scope={query.data.scope} />
          <section className="access-verdict" aria-labelledby="access-verdict">
            <h2 id="access-verdict">{verdicts[query.data.verdict]}</h2>
            <p>
              Audience:{' '}
              {query.data.audience === 'public' ? 'Public / anonymous' : query.data.username} ·
              Effective user access has not been tested.
            </p>
          </section>
          {query.data.subject ? <AccessSubjectEvidence subject={query.data.subject} /> : null}
          <AccessTrace report={query.data} />
          <section className="inspection-limitations">
            <h2>What this report cannot establish</h2>
            <ul>
              {query.data.limitations.map((note) => (
                <li key={note}>{note}</li>
              ))}
            </ul>
          </section>
          <p className="check-meta">
            Inspected {new Date(query.data.checked_at).toLocaleString()} · No sharing or permissions
            were changed.
          </p>
        </>
      ) : null}
    </>
  )
}
