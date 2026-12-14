import { useEffect, useMemo, useState, type ReactNode } from 'react'
import { useQuery } from '@tanstack/react-query'
import { directoryApi } from '../../api/directory'
import {
  peopleAdminApi,
  type ApplyResult,
  type Change,
  type Options,
  type Plan,
} from '../../api/people-admin'
import { Popup, WriteTag } from './kit'

const box = { borderRadius: 14, padding: 12, margin: '8px 0' } as const

/** One dialog for every change: form on top, then Before / After from the server, then confirm. */
export function ChangeDialog({
  title,
  change,
  writesOn,
  onClose,
  onDone,
  children,
  confirmLabel = 'Apply',
  wide = false,
}: {
  title: string
  change: Change | null
  writesOn: boolean
  onClose: () => void
  onDone: () => void
  children?: ReactNode
  confirmLabel?: string
  wide?: boolean
}) {
  const [plan, setPlan] = useState<Plan | null>(null)
  const [error, setError] = useState('')
  const [ok, setOk] = useState(false)
  const [busy, setBusy] = useState(false)
  const [result, setResult] = useState<ApplyResult | null>(null)
  const key = useMemo(() => (change ? JSON.stringify(change) : ''), [change])
  useEffect(() => {
    setOk(false)
    setPlan(null)
    setError('')
    if (!change) return
    let live = true
    const timer = setTimeout(() => {
      peopleAdminApi
        .preview(change)
        .then((value) => live && setPlan(value))
        .catch(
          (e: unknown) => live && setError(e instanceof Error ? e.message : 'Could not preview.'),
        )
    }, 500)
    return () => {
      live = false
      clearTimeout(timer)
    }
    // key stands for change
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key])
  const apply = async () => {
    if (!change || !plan) return
    setBusy(true)
    setError('')
    try {
      setResult(await peopleAdminApi.apply(change, plan.token))
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not apply.')
    } finally {
      setBusy(false)
    }
  }
  const close = () => {
    if (result) onDone()
    onClose()
  }
  return (
    <Popup title={title} onClose={close} wide={wide}>
      <WriteTag />
      {result ? (
        <>
          {result.done.length ? (
            <div style={{ ...box, background: '#d8eee0' }}>
              <b>Done</b>
              {result.done.map((t) => (
                <div key={t}>{t}</div>
              ))}
            </div>
          ) : null}
          {result.failed.length ? (
            <div style={{ ...box, background: '#fde4e4' }}>
              <b>Not done</b>
              {result.failed.map((t) => (
                <div key={t}>{t}</div>
              ))}
            </div>
          ) : null}
          <button type="button" className="j-btn" onClick={close}>
            Close
          </button>
        </>
      ) : (
        <>
          <div className="j-form">{children}</div>
          {error ? (
            <p role="alert" style={{ color: '#a21b1b' }}>
              {error}
            </p>
          ) : null}
          {!change ? <p className="j-muted">Fill in the fields to see Before / After.</p> : null}
          {change && !plan && !error ? (
            <p role="status" className="j-muted">
              Checking…
            </p>
          ) : null}
          {plan ? (
            <>
              <div className="j-ba">
                <div className="j-ba-before">
                  <span>Before</span>
                  <div>{plan.before}</div>
                </div>
                <div className="j-ba-after">
                  <span>After</span>
                  <div>{plan.after}</div>
                </div>
              </div>
              {plan.rows.length ? (
                <div style={{ maxHeight: 220, overflow: 'auto', margin: '8px 0' }}>
                  {plan.rows.map((row) => (
                    <div className="j-row" key={row.username || row.email}>
                      <div className="grow">
                        <b>{row.username || '(no username)'}</b> · {row.name} · {row.role} ·{' '}
                        {row.user_type}
                        {row.notes.map((n) => (
                          <div key={n} className="j-muted">
                            {n}
                          </div>
                        ))}
                        {row.errors.map((n) => (
                          <div key={n} style={{ color: '#a21b1b' }}>
                            {n}
                          </div>
                        ))}
                      </div>
                    </div>
                  ))}
                </div>
              ) : null}
              {plan.errors.length && !plan.rows.length ? (
                <div style={{ ...box, background: '#fde4e4' }}>
                  {plan.errors.map((e) => (
                    <div key={e}>{e}</div>
                  ))}
                </div>
              ) : null}
              {plan.errors.length && plan.rows.length ? (
                <p style={{ color: '#a21b1b' }}>
                  Fix the red rows in the file, then choose it again. Nothing runs until every row
                  is valid.
                </p>
              ) : null}
              {plan.notes.length && !plan.rows.length
                ? plan.notes.map((n) => (
                    <p key={n} className="j-muted">
                      {n}
                    </p>
                  ))
                : null}
              <details className="j-calls">
                <summary>Portal calls ({plan.steps.length})</summary>
                {plan.steps.map((s) => `${s.method} ${s.path}`).join(' · ')}
              </details>
            </>
          ) : null}
          <div className="j-foot">
            <label className="j-confirm">
              <input
                type="checkbox"
                checked={ok}
                disabled={!plan?.ok}
                onChange={(e) => setOk(e.currentTarget.checked)}
              />{' '}
              I confirm this exact change
            </label>
            <button
              type="button"
              className="j-btn"
              disabled={!plan?.ok || !ok || !writesOn || busy}
              onClick={apply}
            >
              {busy ? 'Working…' : writesOn ? confirmLabel : `${confirmLabel} (changes are off)`}
            </button>
          </div>
          {!writesOn ? (
            <p className="j-muted">
              Changes to people are switched off. Turn them on from the People page first. Nothing
              is sent to Portal while off.
            </p>
          ) : null}
        </>
      )}
    </Popup>
  )
}

function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <label style={{ display: 'block', marginBottom: 8 }}>
      <span className="j-muted">{label}</span>
      {children}
    </label>
  )
}

function Select({
  value,
  onChange,
  children,
  label,
}: {
  value: string
  onChange: (v: string) => void
  children: ReactNode
  label: string
}) {
  return (
    <select
      className="j-input"
      aria-label={label}
      value={value}
      onChange={(e) => onChange(e.currentTarget.value)}
      style={{ width: '100%' }}
    >
      {children}
    </select>
  )
}

export function NewUserDialog(props: {
  options: Options
  writesOn: boolean
  onClose: () => void
  onDone: () => void
}) {
  const { options } = props
  const [f, setF] = useState({
    first_name: '',
    last_name: '',
    email: '',
    username: '',
    password: '',
    user_type: '',
    role: '',
  })
  const set = (k: keyof typeof f) => (v: string) =>
    setF((s) => ({ ...s, [k]: v, ...(k === 'user_type' ? { role: '' } : {}) }))
  const type = options.user_types.find((t) => t.id === f.user_type)
  const roles = options.roles.filter((r) => !type || type.role_ids.includes(r.id))
  const complete = Object.values(f).every((v) => v.trim() !== '')
  const change: Change | null = complete ? { op: 'create_user', ...f } : null
  return (
    <ChangeDialog
      title="New user"
      change={change}
      writesOn={props.writesOn}
      onClose={props.onClose}
      onDone={props.onDone}
      confirmLabel="Create user"
    >
      {(['first_name', 'last_name', 'email', 'username'] as const).map((k) => (
        <Field
          key={k}
          label={
            {
              first_name: 'First name',
              last_name: 'Last name',
              email: 'Email',
              username: 'Username (6 to 24 characters)',
            }[k]
          }
        >
          <input
            className="j-input"
            style={{ width: '100%' }}
            value={f[k]}
            onChange={(e) => set(k)(e.currentTarget.value)}
          />
        </Field>
      ))}
      <Field label="Password (8+ characters with a letter and a number)">
        <input
          className="j-input"
          style={{ width: '100%' }}
          type="password"
          autoComplete="new-password"
          value={f.password}
          onChange={(e) => set('password')(e.currentTarget.value)}
        />
      </Field>
      <Field label="User type">
        <Select label="User type" value={f.user_type} onChange={set('user_type')}>
          <option value="">Pick a user type</option>
          {options.user_types.map((t) => (
            <option key={t.id} value={t.id}>
              {t.name}
            </option>
          ))}
        </Select>
      </Field>
      <Field label="Role (only roles that fit the user type)">
        <Select label="Role" value={f.role} onChange={set('role')}>
          <option value="">Pick a role</option>
          {roles.map((r) => (
            <option key={r.id} value={r.id}>
              {r.name}
            </option>
          ))}
        </Select>
      </Field>
    </ChangeDialog>
  )
}

export function ImportDialog(props: {
  writesOn: boolean
  onClose: () => void
  onDone: () => void
}) {
  const [text, setText] = useState('')
  const [name, setName] = useState('')
  const change: Change | null = text ? { op: 'import_users', csv_text: text } : null
  return (
    <ChangeDialog
      title="Add members from a CSV file"
      change={change}
      writesOn={props.writesOn}
      onClose={props.onClose}
      onDone={props.onDone}
      confirmLabel="Create these members"
    >
      <p className="j-muted">
        Same file Portal uses. First line: Email, Role, User Type, First Name, Last Name, Username,
        Password. Role is a role (Viewer, Data Editor, Publisher, a custom role). User Type is
        Viewer, Contributor, Mobile Worker, Creator, Professional.
      </p>
      <input
        type="file"
        accept=".csv,text/csv"
        aria-label="Choose a CSV file"
        onChange={(e) => {
          const file = e.currentTarget.files?.[0]
          if (!file) return
          setName(file.name)
          void file.text().then(setText)
        }}
      />
      {name ? <p className="j-muted">{name}</p> : null}
    </ChangeDialog>
  )
}

export function GroupDialog(props: {
  users: string[]
  writesOn: boolean
  onClose: () => void
  onDone: () => void
}) {
  const [q, setQ] = useState('')
  const [group, setGroup] = useState<{ id: string; title: string } | null>(null)
  const groups = useQuery({
    queryKey: ['jean-pick-groups', q],
    queryFn: ({ signal }) => directoryApi.groups(new URLSearchParams(q ? { q } : {}), signal),
  })
  const change: Change | null = group
    ? { op: 'add_to_group', usernames: props.users, group_id: group.id }
    : null
  return (
    <ChangeDialog
      title="Add to group"
      change={change}
      writesOn={props.writesOn}
      onClose={props.onClose}
      onDone={props.onDone}
      confirmLabel="Add to group"
    >
      <p className="j-muted">Adding: {props.users.join(', ')}</p>
      <input
        className="j-input"
        style={{ width: '100%' }}
        placeholder="Search groups"
        aria-label="Search groups"
        value={q}
        onChange={(e) => setQ(e.currentTarget.value)}
      />
      <div style={{ maxHeight: 200, overflow: 'auto' }}>
        {groups.data?.groups.map((g) => (
          <div
            className="j-row"
            key={g.id}
            role="button"
            tabIndex={0}
            style={{ cursor: 'pointer', background: group?.id === g.id ? '#d8eee0' : undefined }}
            onClick={() => setGroup({ id: g.id, title: g.title })}
            onKeyDown={(e) =>
              e.key === 'Enter' ? setGroup({ id: g.id, title: g.title }) : undefined
            }
          >
            <span className="grow">{g.title}</span>
            <span className="j-muted">{g.member_count ?? '?'} people</span>
          </div>
        ))}
      </div>
      {group ? (
        <p>
          <b>Picked:</b> {group.title}
        </p>
      ) : null}
    </ChangeDialog>
  )
}

export function RoleDialog(props: {
  username: string
  currentRole: string
  currentType: string | null
  options: Options
  writesOn: boolean
  onClose: () => void
  onDone: () => void
}) {
  const [type, setType] = useState(props.currentType ?? '')
  const [role, setRole] = useState('')
  const t = props.options.user_types.find((x) => x.id === type)
  const roles = props.options.roles.filter((r) => !t || t.role_ids.includes(r.id))
  const change: Change | null = role
    ? { op: 'change_role', username: props.username, role, user_type: type || undefined }
    : null
  const now = props.options.user_types.find((x) => x.id === props.currentType)
  return (
    <ChangeDialog
      title="Change user type / role"
      change={change}
      writesOn={props.writesOn}
      onClose={props.onClose}
      onDone={props.onDone}
      confirmLabel="Apply"
    >
      <p>
        Now:{' '}
        <b>
          {now?.name ?? 'type not reported'} / {props.currentRole}
        </b>
      </p>
      <Field label="User type">
        <Select
          label="User type"
          value={type}
          onChange={(v) => {
            setType(v)
            setRole('')
          }}
        >
          {props.currentType ? null : <option value="">Keep as it is</option>}
          {props.options.user_types.map((x) => (
            <option key={x.id} value={x.id}>
              {x.name}
            </option>
          ))}
        </Select>
      </Field>
      <Field label="Role (only roles that fit the user type)">
        <Select label="Role" value={role} onChange={setRole}>
          <option value="">Pick a role</option>
          {roles.map((r) => (
            <option key={r.id} value={r.id}>
              {r.name}
            </option>
          ))}
        </Select>
      </Field>
    </ChangeDialog>
  )
}

export function TypeDialog(props: {
  username: string
  currentType: string | null
  options: Options
  writesOn: boolean
  onClose: () => void
  onDone: () => void
}) {
  const [type, setType] = useState('')
  const now = props.options.user_types.find((x) => x.id === props.currentType)
  const change: Change | null = type
    ? { op: 'change_type', username: props.username, user_type: type }
    : null
  return (
    <ChangeDialog
      title="Change user type"
      change={change}
      writesOn={props.writesOn}
      onClose={props.onClose}
      onDone={props.onDone}
      confirmLabel="Change user type"
    >
      <p>
        Now: <b>{now?.name ?? 'not reported'}</b>
      </p>
      <Field label="New user type">
        <Select label="New user type" value={type} onChange={setType}>
          <option value="">Pick a user type</option>
          {props.options.user_types
            .filter((x) => x.id !== props.currentType)
            .map((x) => (
              <option key={x.id} value={x.id}>
                {x.name}
              </option>
            ))}
        </Select>
      </Field>
    </ChangeDialog>
  )
}

export function PasswordDialog(props: {
  username: string
  writesOn: boolean
  onClose: () => void
  onDone: () => void
}) {
  const [password, setPassword] = useState('')
  const change: Change | null = password
    ? { op: 'reset_password', username: props.username, password }
    : null
  return (
    <ChangeDialog
      title="Reset password"
      change={change}
      writesOn={props.writesOn}
      onClose={props.onClose}
      onDone={props.onDone}
      confirmLabel="Reset password"
    >
      <Field label="New password for this person (never shown again)">
        <input
          className="j-input"
          style={{ width: '100%' }}
          type="password"
          autoComplete="new-password"
          value={password}
          onChange={(e) => setPassword(e.currentTarget.value)}
        />
      </Field>
    </ChangeDialog>
  )
}

export function ToggleDialog(props: {
  username: string
  disabled: boolean
  writesOn: boolean
  onClose: () => void
  onDone: () => void
}) {
  const op = props.disabled ? 'enable' : 'disable'
  return (
    <ChangeDialog
      title={props.disabled ? 'Enable account' : 'Disable account'}
      change={{ op, username: props.username }}
      writesOn={props.writesOn}
      onClose={props.onClose}
      onDone={props.onDone}
      confirmLabel={props.disabled ? 'Enable' : 'Disable'}
    />
  )
}

export function DeleteDialog(props: {
  username: string
  writesOn: boolean
  onClose: () => void
  onDone: () => void
}) {
  const [to, setTo] = useState('')
  const [q, setQ] = useState('')
  const owned = useQuery({
    queryKey: ['jean-owned', props.username],
    queryFn: () => peopleAdminApi.ownership(props.username),
  })
  const others = useQuery({
    queryKey: ['jean-pick-users', q],
    queryFn: ({ signal }) => directoryApi.users(new URLSearchParams(q ? { q } : {}), signal),
    enabled: !!owned.data && (owned.data.items > 0 || owned.data.groups > 0),
  })
  const owns = !!owned.data && (owned.data.items > 0 || owned.data.groups > 0)
  const change: Change | null = owned.data
    ? { op: 'delete_user', username: props.username, ...(owns ? { transfer_to: to } : {}) }
    : null
  const ready = owned.data && (!owns || to !== '')
  return (
    <ChangeDialog
      title="Delete user"
      change={ready ? change : null}
      writesOn={props.writesOn}
      onClose={props.onClose}
      onDone={props.onDone}
      confirmLabel="Delete user"
    >
      {owned.isPending ? <p role="status">Checking what this person owns…</p> : null}
      {owned.isError ? (
        <p role="alert">
          Could not check what this person owns. Nothing is deleted without this check.
        </p>
      ) : null}
      {owned.data ? (
        owns ? (
          <>
            <p>
              This person owns <b>{owned.data.items}</b> items and <b>{owned.data.groups}</b>{' '}
              groups. Pick who receives them; then the account is deleted.
            </p>
            <input
              className="j-input"
              style={{ width: '100%' }}
              placeholder="Search people"
              aria-label="Search people to transfer to"
              value={q}
              onChange={(e) => setQ(e.currentTarget.value)}
            />
            <div style={{ maxHeight: 180, overflow: 'auto' }}>
              {others.data?.users
                .filter((u) => u.username !== props.username)
                .map((u) => (
                  <div
                    className="j-row"
                    key={u.username}
                    role="button"
                    tabIndex={0}
                    style={{
                      cursor: 'pointer',
                      background: to === u.username ? '#d8eee0' : undefined,
                    }}
                    onClick={() => setTo(u.username)}
                    onKeyDown={(e) => (e.key === 'Enter' ? setTo(u.username) : undefined)}
                  >
                    <span className="grow">{u.full_name || u.username}</span>
                    <span className="j-muted">{u.username}</span>
                  </div>
                ))}
            </div>
            {to ? (
              <p>
                <b>Transfer to:</b> {to}
              </p>
            ) : null}
          </>
        ) : (
          <p>This person owns no items or groups. Transfer is not needed.</p>
        )
      ) : null}
    </ChangeDialog>
  )
}
