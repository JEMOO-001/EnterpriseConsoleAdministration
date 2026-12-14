import { useEffect, useState } from 'react'
import { Link, Navigate, useParams } from 'react-router-dom'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { directoryApi } from '../../api/directory'
import { peopleAdminApi } from '../../api/people-admin'
import { useConsoleSession } from '../auth/session-context'
import {
  DeleteDialog,
  GroupDialog,
  ImportDialog,
  NewUserDialog,
  PasswordDialog,
  RoleDialog,
  TypeDialog,
  ToggleDialog,
} from './PeopleDialogs'
import {
  AddPeopleDialog,
  EditGroupDialog,
  GroupDeleteDialog,
  MemberAccessDialog,
  NewGroupDialog,
  OwnerDialog,
  RemovePeopleDialog,
} from './GroupDialogs'
import { DeleteRoleDialog, EditRoleDialog, NewRoleDialog } from './RoleDialogs'
import { Card, PageTitle, SubTabs, Tag, WriteTag } from './kit'
import { Can } from './Needs'

function when(ms: number | null) {
  return ms ? new Date(ms).toLocaleDateString() : 'never'
}

type GDialog = 'gnew' | 'gedit' | 'gadd' | 'gremove' | 'gaccess' | 'gowner' | 'gdelete' | null
type Dialog = 'new' | 'import' | 'group' | 'role' | 'type' | 'password' | 'toggle' | 'delete' | null

export function PeoplePage() {
  const { section = 'users' } = useParams()
  const session = useConsoleSession()
  const client = useQueryClient()
  const signedIn = session.status?.state === 'authenticated'
  const ctx = session.status?.context_id
  const [text, setText] = useState('')
  const [start, setStart] = useState(1)
  const [picked, setPicked] = useState<string | null>(null)
  const [chosen, setChosen] = useState<string[]>([])
  const [dialog, setDialog] = useState<Dialog>(null)
  const [pickedRole, setPickedRole] = useState<string | null>(null)
  const [rDialog, setRDialog] = useState<'rnew' | 'redit' | 'rdelete' | null>(null)
  const [pickedGroup, setPickedGroup] = useState<string | null>(null)
  const [gDialog, setGDialog] = useState<GDialog>(null)
  const [gChosen, setGChosen] = useState<string[]>([])
  const [switchAsk, setSwitchAsk] = useState(false)
  const params = new URLSearchParams()
  if (text.trim()) params.set('q', text.trim())
  if (start > 1) params.set('start', String(start))

  const [seen, setSeen] = useState<
    Record<string, { disabled: boolean | null; role: string | null }>
  >({})
  const options = useQuery({
    queryKey: ['jean-pa-options', ctx],
    queryFn: () => peopleAdminApi.options(),
    enabled: signedIn,
  })
  const roleName = (id: string | null) =>
    id ? (options.data?.roles.find((r) => r.id === id)?.name ?? id) : 'role not reported'
  const writesOn = options.data?.writes_enabled === true
  const counts = {
    users: useQuery({
      queryKey: ['jean-n-users', ctx],
      queryFn: ({ signal }) => directoryApi.users(new URLSearchParams(), signal),
      enabled: signedIn,
    }),
    groups: useQuery({
      queryKey: ['jean-n-groups', ctx],
      queryFn: ({ signal }) => directoryApi.groups(new URLSearchParams(), signal),
      enabled: signedIn,
    }),
  }
  const tabs = [
    {
      to: '/people/users',
      label: `Users${counts.users.data ? ` · ${counts.users.data.total}` : ''}`,
    },
    {
      to: '/people/groups',
      label: `Groups${counts.groups.data ? ` · ${counts.groups.data.total}` : ''}`,
    },
    { to: '/people/roles', label: `Roles${options.data ? ` · ${options.data.roles.length}` : ''}` },
  ]
  const detail = useQuery({
    queryKey: ['jean-user-detail', ctx, picked],
    queryFn: ({ signal }) => directoryApi.user(picked ?? '', signal),
    enabled: signedIn && picked !== null,
  })
  const member = useQuery({
    queryKey: ['jean-member', ctx, picked],
    queryFn: () => peopleAdminApi.member(picked ?? ''),
    enabled: signedIn && picked !== null,
    staleTime: 0,
  })
  useEffect(() => {
    const m = member.data
    if (picked && m)
      setSeen((s) => ({ ...s, [picked]: { disabled: m.disabled, role: m.role_id ?? m.role } }))
  }, [member.data, picked])
  const gdetail = useQuery({
    queryKey: ['jean-gdetail', ctx, pickedGroup],
    queryFn: () => peopleAdminApi.group(pickedGroup ?? ''),
    enabled: signedIn && pickedGroup !== null,
    staleTime: 0,
  })
  const rdetail = useQuery({
    queryKey: ['jean-rdetail', ctx, pickedRole],
    queryFn: () => peopleAdminApi.role(pickedRole ?? ''),
    enabled: signedIn && pickedRole !== null,
    staleTime: 0,
  })
  const users = useQuery({
    queryKey: ['jean-users', ctx, params.toString()],
    queryFn: ({ signal }) => directoryApi.users(params, signal),
    enabled: signedIn && section === 'users',
  })
  const groups = useQuery({
    queryKey: ['jean-groups', ctx, params.toString()],
    queryFn: ({ signal }) => directoryApi.groups(params, signal),
    enabled: signedIn && section === 'groups',
  })
  if (!['users', 'groups', 'roles'].includes(section))
    return <Navigate to="/people/users" replace />
  const active = section === 'users' ? users : section === 'groups' ? groups : null
  const toggle = (name: string) =>
    setChosen((c) => (c.includes(name) ? c.filter((x) => x !== name) : [...c, name]))
  const refresh = () => {
    void client.invalidateQueries({ queryKey: ['jean-users'] })
    void client.invalidateQueries({ queryKey: ['jean-n-users'] })
    void client.invalidateQueries({ queryKey: ['jean-user-detail'] })
    void client.invalidateQueries({ queryKey: ['jean-member'] })
    void client.invalidateQueries({ queryKey: ['jean-gdetail'] })
    void client.invalidateQueries({ queryKey: ['jean-rdetail'] })
    void options.refetch()
    void client.invalidateQueries({ queryKey: ['jean-n-groups'] })
    setGChosen([])
    void client.invalidateQueries({ queryKey: ['jean-groups'] })
    setChosen([])
  }
  const u = detail.data?.user
  const m = member.data
  const typeName =
    options.data?.user_types.find((t) => t.id === (m?.user_type ?? u?.user_type))?.name ??
    'not reported'
  const isDisabled = m?.disabled ?? u?.disabled === true
  const name = u ? u.full_name || u.username : ''
  const close = () => setDialog(null)
  const flip = async (on: boolean) => {
    await peopleAdminApi.setSwitch(on)
    setSwitchAsk(false)
    await options.refetch()
  }
  const open = options.data

  const detailCard =
    section === 'users' && picked ? (
      <Card tone="sand">
        {detail.isPending ? <p role="status">Loading…</p> : null}
        {detail.isError ? <p role="alert">Could not read this person from Portal.</p> : null}
        {u ? (
          <>
            <div className="j-avatar" style={{ width: 56, height: 56, fontSize: 24 }}>
              {name.charAt(0).toUpperCase()}
            </div>
            <h2 style={{ margin: '10px 0 2px' }}>{name}</h2>
            <div className="j-muted">
              {member.isPending
                ? 'Reading role from Portal…'
                : roleName(m?.role_id ?? m?.role ?? u.role_id ?? u.role)}
            </div>
            <details style={{ marginTop: 8 }}>
              <summary style={{ cursor: 'pointer' }}>Details</summary>
              <div className="j-muted" style={{ marginTop: 6, lineHeight: 1.7 }}>
                Username: {u.username}
                <br />
                User type: {typeName}
                <br />
                Status: {isDisabled ? 'Disabled' : 'Active'}
                <br />
                Last login: {when(u.last_login_ms)}
                <br />
                Created: {when(u.created_ms)}
                <br />
                Provider: {u.provider ?? 'not reported'}
              </div>
            </details>
            <h3>Member of</h3>
            {detail.data?.groups === null ? (
              <p className="j-muted">Portal did not report groups.</p>
            ) : null}
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
              {detail.data?.groups?.map((m) => (
                <Link key={m.group.id} className="j-btn2" to="/people/groups">
                  {m.group.title}
                </Link>
              ))}
            </div>
            <h3>Actions</h3>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
              <Link className="j-btn" to="/sharing/connections">
                Can they open an item?
              </Link>
              <Can change="add_to_group">
                <button type="button" className="j-btn2" onClick={() => setDialog('group')}>
                  Add to group…
                </button>
              </Can>
              <Can change="change_role">
                <button type="button" className="j-btn2" onClick={() => setDialog('role')}>
                  Change role / type…
                </button>
              </Can>
              <Can change="reset_password">
                <button type="button" className="j-btn2" onClick={() => setDialog('password')}>
                  Reset password…
                </button>
              </Can>
              <Can change="disable">
                <button type="button" className="j-btn2" onClick={() => setDialog('toggle')}>
                  {isDisabled ? 'Enable…' : 'Disable…'}
                </button>
              </Can>
              <Can change="delete_user">
                <button type="button" className="j-btn2" onClick={() => setDialog('delete')}>
                  Delete…
                </button>
              </Can>
            </div>
            <p style={{ marginTop: 12 }}>
              <WriteTag />
            </p>
          </>
        ) : null}
      </Card>
    ) : null

  const gs = gdetail.data?.group
  const gp = gdetail.data?.people
  const gAll = gp
    ? [
        ...(gp.owner ? [{ n: gp.owner, t: 'Owner' }] : []),
        ...gp.admins.map((n) => ({ n, t: 'Group manager' })),
        ...gp.members.map((n) => ({ n, t: 'Member' })),
      ]
    : []
  const gClose = () => setGDialog(null)
  const gDone = () => {
    refresh()
    void gdetail.refetch()
  }
  const groupCard =
    section === 'groups' && pickedGroup ? (
      <Card tone="sand">
        {gdetail.isPending ? <p role="status">Loading…</p> : null}
        {gdetail.isError ? <p role="alert">Could not read this group from Portal.</p> : null}
        {gs && gp ? (
          <>
            <h2 style={{ margin: '4px 0 2px' }}>{gs.title}</h2>
            <div className="j-muted">
              Owner {gs.owner || gp.owner} · {gp.admins.length + gp.members.length} people
            </div>
            <details style={{ marginTop: 8 }}>
              <summary style={{ cursor: 'pointer' }}>Details</summary>
              <div className="j-muted" style={{ marginTop: 6, lineHeight: 1.7 }}>
                Visible to: {gs.access || 'not reported'}
                <br />
                Invitation only: {gs.invitation_only ? 'yes' : 'no'}
                <br />
                View only: {gs.view_only ? 'yes' : 'no'}
                <br />
                Summary: {gs.snippet || 'none'}
                <br />
                Tags: {gs.tags || 'none'}
                <br />
                Description: {gs.description || 'none'}
              </div>
            </details>
            <h3>People</h3>
            <div style={{ maxHeight: 240, overflow: 'auto' }}>
              {gAll.map((m) => (
                <div className="j-row" key={m.n}>
                  <input
                    type="checkbox"
                    disabled={m.t === 'Owner'}
                    aria-label={`Select ${m.n}`}
                    checked={gChosen.includes(m.n)}
                    onChange={() =>
                      setGChosen((c) =>
                        c.includes(m.n) ? c.filter((x) => x !== m.n) : [...c, m.n],
                      )
                    }
                  />
                  <span className="grow">{m.n}</span>
                  <Tag tone="ok">{m.n === (gs.owner || gp.owner) ? 'Owner' : m.t}</Tag>
                </div>
              ))}
            </div>
            {gChosen.length ? (
              <div style={{ display: 'flex', gap: 8, marginTop: 8 }}>
                <Can change="group_member_type">
                  <button type="button" className="j-btn2" onClick={() => setGDialog('gaccess')}>
                    Change access…
                  </button>
                </Can>
                <Can change="group_remove">
                  <button type="button" className="j-btn2" onClick={() => setGDialog('gremove')}>
                    Remove…
                  </button>
                </Can>
              </div>
            ) : null}
            <h3>Actions</h3>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
              <Can change="add_to_group">
                <button type="button" className="j-btn2" onClick={() => setGDialog('gadd')}>
                  Add people…
                </button>
              </Can>
              <Can change="group_update">
                <button type="button" className="j-btn2" onClick={() => setGDialog('gedit')}>
                  Edit group…
                </button>
              </Can>
              <Can change="group_owner">
                <button type="button" className="j-btn2" onClick={() => setGDialog('gowner')}>
                  Change owner…
                </button>
              </Can>
              <Can change="group_delete">
                <button type="button" className="j-btn2" onClick={() => setGDialog('gdelete')}>
                  Delete group…
                </button>
              </Can>
            </div>
            <p style={{ marginTop: 12 }}>
              <WriteTag />
            </p>
          </>
        ) : null}
      </Card>
    ) : null

  const rd = rdetail.data
  const rClose = () => setRDialog(null)
  const roleCard =
    section === 'roles' && pickedRole ? (
      <Card tone="sand">
        {rdetail.isPending ? <p role="status">Loading…</p> : null}
        {rdetail.isError ? <p role="alert">Could not read this role from Portal.</p> : null}
        {rd ? (
          <>
            <h2 style={{ margin: '4px 0 2px' }}>{rd.name}</h2>
            <div className="j-muted">
              {rd.builtin ? 'Built-in role (read-only)' : 'Custom role'} · {rd.members.length}{' '}
              people
            </div>
            {rd.description ? <p>{rd.description}</p> : null}
            <details style={{ marginTop: 8 }}>
              <summary style={{ cursor: 'pointer' }}>
                Privileges ({rd.privileges_reported ? rd.privileges.length : 'not reported'})
              </summary>
              <div
                className="j-muted"
                style={{
                  marginTop: 6,
                  maxHeight: 200,
                  overflow: 'auto',
                  fontSize: 13,
                  lineHeight: 1.6,
                }}
              >
                {rd.privileges.map((p) => (
                  <div key={p}>{p}</div>
                ))}
              </div>
            </details>
            <h3>People with this role</h3>
            <div style={{ maxHeight: 180, overflow: 'auto' }}>
              {rd.members.length ? (
                rd.members.map((m) => (
                  <div className="j-row" key={m}>
                    {m}
                  </div>
                ))
              ) : (
                <p className="j-muted">No one, or Portal did not report it.</p>
              )}
            </div>
            {!rd.builtin ? (
              <>
                <h3>Actions</h3>
                <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                  <Can change="role_update">
                    <button type="button" className="j-btn2" onClick={() => setRDialog('redit')}>
                      Edit role…
                    </button>
                  </Can>
                  <Can change="role_delete">
                    <button type="button" className="j-btn2" onClick={() => setRDialog('rdelete')}>
                      Delete role…
                    </button>
                  </Can>
                </div>
                <p style={{ marginTop: 12 }}>
                  <WriteTag />
                </p>
              </>
            ) : null}
          </>
        ) : null}
      </Card>
    ) : null

  return (
    <>
      <PageTitle>People</PageTitle>
      <div
        style={{
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          gap: 12,
          flexWrap: 'wrap',
        }}
      >
        <SubTabs tabs={tabs} />
        {section === 'roles' && open ? (
          <div style={{ display: 'flex', gap: 8 }}>
            <Can change="role_create">
              <button type="button" className="j-btn" onClick={() => setRDialog('rnew')}>
                + New role
              </button>
            </Can>
          </div>
        ) : null}
        {section === 'groups' && open ? (
          <div style={{ display: 'flex', gap: 8 }}>
            <Can change="group_create">
              <button type="button" className="j-btn" onClick={() => setGDialog('gnew')}>
                + New group
              </button>
            </Can>
          </div>
        ) : null}
        {section === 'users' && open ? (
          <div style={{ display: 'flex', gap: 8 }}>
            <Can change="import_users">
              <button type="button" className="j-btn2" onClick={() => setDialog('import')}>
                Add from CSV…
              </button>
            </Can>
            <Can change="create_user">
              <button type="button" className="j-btn" onClick={() => setDialog('new')}>
                + New user
              </button>
            </Can>
          </div>
        ) : null}
      </div>
      {signedIn && open ? (
        <p className="j-muted" style={{ margin: '8px 0' }}>
          Changes to people: <b>{writesOn ? 'ON' : 'OFF'}</b>{' '}
          {switchAsk ? (
            <>
              {writesOn
                ? 'Turn changes off?'
                : 'Allow this Console to change people in Portal? Every change still needs a preview and a tick.'}{' '}
              <button type="button" className="j-btn2" onClick={() => void flip(!writesOn)}>
                Yes
              </button>{' '}
              <button type="button" className="j-btn2" onClick={() => setSwitchAsk(false)}>
                No
              </button>
            </>
          ) : (
            <button type="button" className="j-btn2" onClick={() => setSwitchAsk(true)}>
              {writesOn ? 'Turn off' : 'Turn on'}
            </button>
          )}
        </p>
      ) : null}
      {!signedIn ? (
        <Card tone="sand">
          <p>Sign in to see people and groups from your Portal.</p>
        </Card>
      ) : (
        <div
          style={{
            display: 'grid',
            gridTemplateColumns:
              (section === 'users' && picked) ||
              (section === 'groups' && pickedGroup) ||
              (section === 'roles' && pickedRole)
                ? 'minmax(0,1fr) 380px'
                : '1fr',
            gap: 16,
            alignItems: 'start',
          }}
        >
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
            {active?.isPending ? <p role="status">Loading…</p> : null}
            {active?.isError ? <p role="alert">Could not read this list from Portal.</p> : null}
            {section === 'users' && users.data
              ? users.data.users.map((user) => (
                  <div
                    className="j-row"
                    key={user.username}
                    style={{ cursor: 'pointer' }}
                    onClick={() => setPicked(user.username)}
                  >
                    <input
                      type="checkbox"
                      aria-label={`Select ${user.username}`}
                      checked={chosen.includes(user.username)}
                      onClick={(e) => e.stopPropagation()}
                      onChange={() => toggle(user.username)}
                    />
                    <div className="j-avatar">
                      {(user.full_name || user.username).charAt(0).toUpperCase()}
                    </div>
                    <div className="grow">
                      <button
                        type="button"
                        className="j-name-btn"
                        onClick={() => setPicked(user.username)}
                      >
                        {user.full_name || user.username}
                      </button>
                      <div className="j-muted">
                        {user.username} · last login {when(user.last_login_ms)}
                      </div>
                    </div>
                    <Tag tone={(seen[user.username]?.disabled ?? user.disabled) ? 'bad' : 'ok'}>
                      {(seen[user.username]?.disabled ?? user.disabled) ? 'Disabled' : 'Active'}
                    </Tag>
                  </div>
                ))
              : null}
            {section === 'groups' && groups.data
              ? groups.data.groups.map((group) => (
                  <div
                    className="j-row"
                    key={group.id}
                    role="button"
                    tabIndex={0}
                    style={{
                      cursor: 'pointer',
                      background: pickedGroup === group.id ? '#fff3dc' : undefined,
                    }}
                    onClick={() => {
                      setPickedGroup(group.id)
                      setGChosen([])
                    }}
                    onKeyDown={(e) => (e.key === 'Enter' ? setPickedGroup(group.id) : undefined)}
                  >
                    <div className="grow">
                      <b>{group.title}</b>
                      <div className="j-muted">
                        {group.member_count === null
                          ? 'members not reported'
                          : `${group.member_count} people`}{' '}
                        · owner {group.owner}
                      </div>
                    </div>
                  </div>
                ))
              : null}
            {section === 'roles' && open
              ? open.roles.map((role) => (
                  <div
                    className="j-row"
                    key={role.id}
                    role="button"
                    tabIndex={0}
                    style={{
                      cursor: 'pointer',
                      background: pickedRole === role.id ? '#fff3dc' : undefined,
                    }}
                    onClick={() => setPickedRole(role.id)}
                    onKeyDown={(e) => (e.key === 'Enter' ? setPickedRole(role.id) : undefined)}
                  >
                    <div className="grow">
                      <b>{role.name}</b>
                    </div>
                    <Tag tone="ok">
                      {role.id.startsWith('org_') || /^i[A-Z]{15}$/.test(role.id)
                        ? 'Built-in'
                        : 'Custom'}
                    </Tag>
                  </div>
                ))
              : null}
            {section === 'users' && users.data && users.data.total === 0 && !text.trim() ? (
              <p>
                Portal returned an empty list without a search. This is not "no people": type a name
                above.
              </p>
            ) : null}
            {section === 'users' && chosen.length > 0 ? (
              <div
                style={{
                  background: '#1d1b19',
                  color: '#fff',
                  borderRadius: 16,
                  padding: 12,
                  display: 'flex',
                  gap: 8,
                  alignItems: 'center',
                  marginTop: 12,
                }}
              >
                <b style={{ flex: 1 }}>{chosen.length} selected</b>
                <Can change="add_to_group">
                  <button type="button" className="j-btn2" onClick={() => setDialog('group')}>
                    Add to group…
                  </button>
                </Can>
              </div>
            ) : null}
            {active?.data ? (
              <div style={{ display: 'flex', gap: 8, marginTop: 12 }}>
                <button
                  type="button"
                  className="j-btn2"
                  disabled={start <= 1}
                  onClick={() => setStart(Math.max(1, start - 20))}
                >
                  Previous
                </button>
                <button
                  type="button"
                  className="j-btn2"
                  disabled={active.data.next_start < 1}
                  onClick={() => setStart(active.data.next_start)}
                >
                  Next
                </button>
              </div>
            ) : null}
            {active?.data ? (
              <p className="j-muted" style={{ marginTop: 12 }}>
                Showing {start}-{start + 19} of {active.data.total}. Every change opens a preview
                with Before / After and a confirm tick.
              </p>
            ) : null}
          </Card>
          {detailCard}
          {groupCard}
          {roleCard}
        </div>
      )}
      {rDialog === 'rnew' ? (
        <NewRoleDialog writesOn={writesOn} onClose={rClose} onDone={refresh} />
      ) : null}
      {rd && rDialog === 'redit' ? (
        <EditRoleDialog role={rd} writesOn={writesOn} onClose={rClose} onDone={refresh} />
      ) : null}
      {rd && rDialog === 'rdelete' ? (
        <DeleteRoleDialog
          role={rd}
          writesOn={writesOn}
          onClose={rClose}
          onDone={() => {
            refresh()
            setPickedRole(null)
          }}
        />
      ) : null}
      {gDialog === 'gnew' ? (
        <NewGroupDialog writesOn={writesOn} onClose={gClose} onDone={gDone} />
      ) : null}
      {gs && gp && gDialog === 'gedit' ? (
        <EditGroupDialog group={gs} writesOn={writesOn} onClose={gClose} onDone={gDone} />
      ) : null}
      {gs && gp && gDialog === 'gadd' ? (
        <AddPeopleDialog
          group={gs}
          existing={[...gp.admins, ...gp.members]}
          writesOn={writesOn}
          onClose={gClose}
          onDone={gDone}
        />
      ) : null}
      {gs && gDialog === 'gremove' ? (
        <RemovePeopleDialog
          group={gs}
          users={gChosen}
          writesOn={writesOn}
          onClose={gClose}
          onDone={gDone}
        />
      ) : null}
      {gs && gDialog === 'gaccess' ? (
        <MemberAccessDialog
          group={gs}
          users={gChosen}
          writesOn={writesOn}
          onClose={gClose}
          onDone={gDone}
        />
      ) : null}
      {gs && gDialog === 'gowner' ? (
        <OwnerDialog group={gs} writesOn={writesOn} onClose={gClose} onDone={gDone} />
      ) : null}
      {gs && gDialog === 'gdelete' ? (
        <GroupDeleteDialog
          group={gs}
          writesOn={writesOn}
          onClose={gClose}
          onDone={() => {
            gDone()
            setPickedGroup(null)
          }}
        />
      ) : null}
      {open && dialog === 'new' ? (
        <NewUserDialog options={open} writesOn={writesOn} onClose={close} onDone={refresh} />
      ) : null}
      {dialog === 'import' ? (
        <ImportDialog writesOn={writesOn} onClose={close} onDone={refresh} />
      ) : null}
      {dialog === 'group' ? (
        <GroupDialog
          users={chosen.length ? chosen : picked ? [picked] : []}
          writesOn={writesOn}
          onClose={close}
          onDone={refresh}
        />
      ) : null}
      {open && dialog === 'role' && picked ? (
        <RoleDialog
          username={picked}
          currentRole={roleName(m?.role_id ?? m?.role ?? u?.role_id ?? u?.role ?? null)}
          currentType={m?.user_type ?? u?.user_type ?? null}
          options={open}
          writesOn={writesOn}
          onClose={close}
          onDone={refresh}
        />
      ) : null}
      {open && dialog === 'type' && picked ? (
        <TypeDialog
          username={picked}
          currentType={m?.user_type ?? u?.user_type ?? null}
          options={open}
          writesOn={writesOn}
          onClose={close}
          onDone={refresh}
        />
      ) : null}
      {dialog === 'password' && picked ? (
        <PasswordDialog username={picked} writesOn={writesOn} onClose={close} onDone={refresh} />
      ) : null}
      {dialog === 'toggle' && picked ? (
        <ToggleDialog
          username={picked}
          disabled={isDisabled}
          writesOn={writesOn}
          onClose={close}
          onDone={refresh}
        />
      ) : null}
      {dialog === 'delete' && picked ? (
        <DeleteDialog
          username={picked}
          writesOn={writesOn}
          onClose={close}
          onDone={() => {
            refresh()
            setPicked(null)
          }}
        />
      ) : null}
    </>
  )
}
