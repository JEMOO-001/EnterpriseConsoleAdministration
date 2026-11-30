import { useState } from 'react'
import { Navigate, useParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { directoryApi } from '../../api/directory'
import { useConsoleSession } from '../auth/session-context'
import { Link } from 'react-router-dom'
import { Card, PageTitle, Popup, SubTabs, Tag, WriteTag } from './kit'

function when(ms: number | null) {
  return ms ? new Date(ms).toLocaleDateString() : 'never'
}

/** People: read-only for now. Writes (new user, new group, bulk) arrive in phase 5 behind preview + confirm. */
export function PeoplePage() {
  const { section = 'users' } = useParams()
  const session = useConsoleSession()
  const signedIn = session.status?.state === 'authenticated'
  const [text, setText] = useState('')
  const [start, setStart] = useState(1)
  const [picked, setPicked] = useState<string | null>(null)
  const [change, setChange] = useState<{ title: string; before: string; after: string } | null>(null)
  const [ok, setOk] = useState(false)
  const params = new URLSearchParams()
  if (text.trim()) params.set('q', text.trim())
  if (start > 1) params.set('start', String(start))
  const counts = {
    users: useQuery({ queryKey: ['jean-n-users', session.status?.context_id], queryFn: ({ signal }) => directoryApi.users(new URLSearchParams(), signal), enabled: signedIn }),
    groups: useQuery({ queryKey: ['jean-n-groups', session.status?.context_id], queryFn: ({ signal }) => directoryApi.groups(new URLSearchParams(), signal), enabled: signedIn }),
    roles: useQuery({ queryKey: ['jean-roles', session.status?.context_id], queryFn: ({ signal }) => directoryApi.roles(new URLSearchParams(), signal), enabled: signedIn }),
  }
  const tabs = [
    { to: '/people/users', label: `Users${counts.users.data ? ` · ${counts.users.data.total}` : ''}` },
    { to: '/people/groups', label: `Groups${counts.groups.data ? ` · ${counts.groups.data.total}` : ''}` },
    { to: '/people/roles', label: `Roles${counts.roles.data ? ` · ${counts.roles.data.roles.length}` : ''}` },
  ]
  const [chosen, setChosen] = useState<string[]>([])
  const [form, setForm] = useState<'user' | 'group' | null>(null)
  const [f1, setF1] = useState('')
  const [f2, setF2] = useState('')
  const [f3, setF3] = useState('')
  const toggle = (name: string) => setChosen((c) => (c.includes(name) ? c.filter((x) => x !== name) : [...c, name]))
  const detail = useQuery({
    queryKey: ['jean-user-detail', session.status?.context_id, picked],
    queryFn: ({ signal }) => directoryApi.user(picked ?? '', signal),
    enabled: signedIn && picked !== null,
  })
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
  const u = detail.data?.user
  const name = u ? u.full_name || u.username : ''
  const ask = (title: string, after: string) => {
    setOk(false)
    setChange({ title, before: `${name} (${u?.username}) as it is now: ${u?.role ?? 'role not reported'}, ${u?.disabled ? 'disabled' : 'active'}`, after })
  }
  const detailCard = section === 'users' && picked ? (
    <Card tone="sand">
      {detail.isPending ? <p role="status">Loading…</p> : null}
      {detail.isError ? <p role="alert">Could not read this person from Portal.</p> : null}
      {u ? (
        <>
          <div className="j-avatar" style={{ width: 56, height: 56, fontSize: 24 }}>{name.charAt(0).toUpperCase()}</div>
          <h2 style={{ margin: '10px 0 2px' }}>{name}</h2>
          <div className="j-muted">{u.username} · {u.role ?? 'role not reported'} · last login {when(u.last_login_ms)}</div>
          <h3>Member of</h3>
          {detail.data?.groups === null ? <p className="j-muted">Portal did not report groups.</p> : null}
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
            {detail.data?.groups?.map((m) => (
              <Link key={m.group.id} className="j-btn2" to="/people/groups">{m.group.title}</Link>
            ))}
          </div>
          <h3>Actions</h3>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
            <Link className="j-btn" to="/sharing/connections">Can they open an item?</Link>
            <button type="button" className="j-btn2" onClick={() => ask('Add to group', `${name} is added to the group you pick next. All other groups stay.`)}>Add to group…</button>
            <button type="button" className="j-btn2" onClick={() => ask('Change role', `${name} gets the role you pick next. Groups stay.`)}>Change role…</button>
            <button type="button" className="j-btn2" onClick={() => ask('Reset password', `Portal sends ${name} a password reset. The password is never shown here.`)}>Reset password…</button>
            <button type="button" className="j-btn2" onClick={() => ask(u.disabled ? 'Enable account' : 'Disable account', u.disabled ? `${name} can sign in again.` : `${name} cannot sign in. Items and groups stay.`)}>{u.disabled ? 'Enable…' : 'Disable…'}</button>
            <button type="button" className="j-btn2" onClick={() => ask('Delete user', `${name} is removed from Portal. Their items must be moved first.`)}>Delete…</button>
          </div>
          <p style={{ marginTop: 12 }}><WriteTag /></p>
        </>
      ) : null}
    </Card>
  ) : null
  if (!['users', 'groups', 'roles'].includes(section)) return <Navigate to="/people/users" replace />
  const active = section === 'users' ? users : section === 'groups' ? groups : roles
  return (
    <>
      <PageTitle>People</PageTitle>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 12 }}>
        <SubTabs tabs={tabs} />
        {section === 'users' ? <button type="button" className="j-btn" onClick={() => { setOk(false); setF1(''); setF2(''); setF3('org_user'); setForm('user') }}>+ New user</button> : null}
        {section === 'groups' ? <button type="button" className="j-btn" onClick={() => { setOk(false); setF1(''); setF2(''); setChosen([]); setForm('group') }}>+ New group</button> : null}
      </div>
      {!signedIn ? (
        <Card tone="sand">
          <p>Sign in to see people and groups from your Portal.</p>
        </Card>
      ) : (
        <div style={{ display: 'grid', gridTemplateColumns: section === 'users' && picked ? 'minmax(0,1fr) 380px' : '1fr', gap: 16, alignItems: 'start' }}>
        <Card>
          {section !== 'roles' ? (
            <input
              className="j-input"
              aria-label={section === 'users' ? 'Search people' : 'Search groups'}
              placeholder={section === 'users' ? 'Search people' : 'Search groups'}
              value={text}
              onChange={(event) => {
                setText(event.currentTarget.value)
                setStart(1)
              }}
              style={{ marginBottom: 12 }}
            />
          ) : null}
          {active.isPending ? <p role="status">Loading…</p> : null}
          {active.isError ? <p role="alert">Could not read this list from Portal.</p> : null}
          {section === 'users' && users.data
            ? users.data.users.map((user) => (
                <div
                  className="j-row"
                  key={user.username}
                  role="button"
                  tabIndex={0}
                  style={{ cursor: 'pointer' }}
                  onClick={() => setPicked(user.username)}
                  onKeyDown={(e) => (e.key === 'Enter' ? setPicked(user.username) : undefined)}
                >
                  <input
                    type="checkbox"
                    aria-label={`Select ${user.username}`}
                    checked={chosen.includes(user.username)}
                    onClick={(e) => e.stopPropagation()}
                    onChange={() => toggle(user.username)}
                  />
                  <div className="j-avatar">{(user.full_name || user.username).charAt(0).toUpperCase()}</div>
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
          {section === 'users' && chosen.length > 0 ? (
            <div style={{ background: '#1d1b19', color: '#fff', borderRadius: 16, padding: 12, display: 'flex', gap: 8, alignItems: 'center', marginTop: 12 }}>
              <b style={{ flex: 1 }}>{chosen.length} selected</b>
              {[['Add to group…', 'are added to the group you pick next'], ['Change role…', 'get the role you pick next'], ['Disable…', 'cannot sign in']].map(([t, a]) => (
                <button key={t} type="button" className="j-btn2" onClick={() => { setOk(false); setChange({ title: t.replace('…', ''), before: `${chosen.length} people as they are now: ${chosen.join(', ')}`, after: `${chosen.length} people ${a}.` }) }}>{t}</button>
              ))}
            </div>
          ) : null}
          {active.data && section !== 'roles' ? (
            <div style={{ display: 'flex', gap: 8, marginTop: 12 }}>
              <button type="button" className="j-btn2" disabled={start <= 1} onClick={() => setStart(Math.max(1, start - 20))}>
                Previous
              </button>
              <button type="button" className="j-btn2" disabled={active.data.next_start < 1} onClick={() => setStart(active.data.next_start)}>
                Next
              </button>
            </div>
          ) : null}
          {active.data ? (
            <p className="j-muted" style={{ marginTop: 12 }}>
              Showing {section === 'roles' ? roles.data?.roles.length : `${start}-${start + 19}`} of {active.data.total}. Read only: changes to
              people arrive with preview + confirm and stay off until you switch them on.
            </p>
          ) : null}
        </Card>
        {detailCard}
        </div>
      )}
      {form ? (
        <Popup title={form === 'user' ? 'New user' : 'New group'} onClose={() => setForm(null)}>
          <WriteTag />
          <input className="j-input" style={{ margin: '12px 0 8px' }} placeholder={form === 'user' ? 'Username' : 'Group name'} value={f1} onChange={(e) => setF1(e.currentTarget.value)} />
          {form === 'user' ? (
            <>
              <input className="j-input" style={{ marginBottom: 8 }} placeholder="Full name" value={f2} onChange={(e) => setF2(e.currentTarget.value)} />
              <input className="j-input" style={{ marginBottom: 8 }} placeholder="Role" value={f3} onChange={(e) => setF3(e.currentTarget.value)} />
            </>
          ) : (
            <>
              <p className="j-muted">Members: pick people on the Users tab first (selected: {chosen.length}).</p>
            </>
          )}
          <div style={{ background: '#f4f0ea', borderRadius: 14, padding: 12, margin: '8px 0' }}><b>Before</b><div>{form === 'user' ? 'Account does not exist' : 'Group does not exist'}</div></div>
          <div style={{ background: '#d8eee0', borderRadius: 14, padding: 12 }}>
            <b>After</b>
            <div>{form === 'user' ? `${f1 || '…'} (${f2 || 'no name yet'}) created with role ${f3 || '…'}. Password is set by Portal and never shown.` : `${f1 || '…'} created with ${chosen.length} members: ${chosen.join(', ') || 'none'}`}</div>
          </div>
          <label style={{ display: 'block', margin: '12px 0' }}><input type="checkbox" checked={ok} onChange={(e) => setOk(e.currentTarget.checked)} /> I confirm this exact change</label>
          <button type="button" className="j-btn" disabled>Create (writes are off)</button>
          <p className="j-muted">Nothing is sent to Portal. Creating stays off until the administrator switches writes on and the Portal write call is verified.</p>
        </Popup>
      ) : null}
      {change ? (
        <Popup title={change.title} onClose={() => setChange(null)}>
          <WriteTag />
          <div style={{ background: '#f4f0ea', borderRadius: 14, padding: 12, margin: '12px 0 8px' }}>
            <b>Before</b>
            <div>{change.before}</div>
          </div>
          <div style={{ background: '#d8eee0', borderRadius: 14, padding: 12 }}>
            <b>After</b>
            <div>{change.after}</div>
          </div>
          <label style={{ display: 'block', margin: '12px 0' }}>
            <input type="checkbox" checked={ok} onChange={(e) => setOk(e.currentTarget.checked)} /> I confirm this exact change
          </label>
          <button type="button" className="j-btn" disabled>
            Apply (writes are off)
          </button>
          <p className="j-muted">Nothing is sent to Portal. Applying stays off until the Console administrator switches writes on and the Portal write call has been verified.</p>
        </Popup>
      ) : null}
    </>
  )
}
