import { useState } from 'react'
import { Navigate, useParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { directoryApi } from '../../api/directory'
import { useConsoleSession } from '../auth/session-context'
import { Card, PageTitle, SubTabs, Tag } from './kit'

const TABS = [
  { to: '/people/users', label: 'Users' },
  { to: '/people/groups', label: 'Groups' },
  { to: '/people/roles', label: 'Roles' },
]

function when(ms: number | null) {
  return ms ? new Date(ms).toLocaleDateString() : 'never'
}

/** People: read-only for now. Writes (new user, new group, bulk) arrive in phase 5 behind preview + confirm. */
export function PeoplePage() {
  const { section = 'users' } = useParams()
  const session = useConsoleSession()
  const signedIn = session.status?.state === 'authenticated'
  const [text, setText] = useState('')
  const params = new URLSearchParams()
  if (text.trim()) params.set('q', text.trim())
  const users = useQuery({
    queryKey: ['jean-users', session.status?.context_id, params.toString()],
    queryFn: ({ signal }) => directoryApi.users(params, signal),
    enabled: signedIn && section === 'users',
  })
  const groups = useQuery({
    queryKey: ['jean-groups', session.status?.context_id, params.toString()],
    queryFn: ({ signal }) => directoryApi.groups(params, signal),
    enabled: signedIn && section === 'groups',
  })
  const roles = useQuery({
    queryKey: ['jean-roles', session.status?.context_id],
    queryFn: ({ signal }) => directoryApi.roles(new URLSearchParams(), signal),
    enabled: signedIn && section === 'roles',
  })
  if (!['users', 'groups', 'roles'].includes(section)) return <Navigate to="/people/users" replace />
  const active = section === 'users' ? users : section === 'groups' ? groups : roles
  return (
    <>
      <PageTitle>People</PageTitle>
      <SubTabs tabs={TABS} />
      {!signedIn ? (
        <Card tone="sand">
          <p>Sign in to see people and groups from your Portal.</p>
        </Card>
      ) : (
        <Card>
          {section !== 'roles' ? (
            <input
              className="j-input"
              aria-label={section === 'users' ? 'Search people' : 'Search groups'}
              placeholder={section === 'users' ? 'Search people' : 'Search groups'}
              value={text}
              onChange={(event) => setText(event.currentTarget.value)}
              style={{ marginBottom: 12 }}
            />
          ) : null}
          {active.isPending ? <p role="status">Loading…</p> : null}
          {active.isError ? <p role="alert">Could not read this list from Portal.</p> : null}
          {section === 'users' && users.data
            ? users.data.users.map((user) => (
                <div className="j-row" key={user.username}>
                  <div className="grow">
                    <b>{user.full_name || user.username}</b>
                    <div className="j-muted">
                      {user.username} · {user.role ?? 'role not reported'} · last login {when(user.last_login_ms)}
                    </div>
                  </div>
                  <Tag tone={user.disabled ? 'bad' : 'ok'}>{user.disabled ? 'Disabled' : 'Active'}</Tag>
                </div>
              ))
            : null}
          {section === 'groups' && groups.data
            ? groups.data.groups.map((group) => (
                <div className="j-row" key={group.id}>
                  <div className="grow">
                    <b>{group.title}</b>
                    <div className="j-muted">
                      {group.member_count === null ? 'members not reported' : `${group.member_count} people`} · owner {group.owner}
                    </div>
                  </div>
                </div>
              ))
            : null}
          {section === 'roles' && roles.data
            ? roles.data.roles.map((role) => (
                <div className="j-row" key={role.id}>
                  <div className="grow">
                    <b>{role.name}</b>
                    <div className="j-muted">{role.description ?? 'no description'}</div>
                  </div>
                </div>
              ))
            : null}
          {active.data && active.data.total === 0 && !text.trim() && section !== 'roles' ? (
            <p>
              Portal returned an empty list without a search. This is not "no people": try typing a name above (the search asks Portal directly), or ask the Portal admin to let this account list members.
            </p>
          ) : null}
          {active.data ? (
            <p className="j-muted" style={{ marginTop: 12 }}>
              Showing the first {section === 'roles' ? roles.data?.roles.length : 20} of {active.data.total}. Read only: changes to
              people arrive with preview + confirm and stay off until you switch them on.
            </p>
          ) : null}
        </Card>
      )}
    </>
  )
}
