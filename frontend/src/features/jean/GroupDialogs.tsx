import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { directoryApi } from '../../api/directory'
import type { Change, GroupState } from '../../api/people-admin'
import { ChangeDialog } from './PeopleDialogs'

type Common = { writesOn: boolean; onClose: () => void; onDone: () => void }

const input = { width: '100%' } as const

function Label({ text, children }: { text: string; children: React.ReactNode }) {
  return (
    <label style={{ display: 'block', margin: '8px 0' }}>
      <span className="j-muted" style={{ display: 'block', fontSize: 13 }}>
        {text}
      </span>
      {children}
    </label>
  )
}

function Pick({
  value,
  onChange,
  options,
  label,
}: {
  value: string
  onChange: (v: string) => void
  options: [string, string][]
  label: string
}) {
  return (
    <select
      className="j-input"
      style={input}
      aria-label={label}
      value={value}
      onChange={(e) => onChange(e.currentTarget.value)}
    >
      {options.map(([v, t]) => (
        <option key={v} value={v}>
          {t}
        </option>
      ))}
    </select>
  )
}

const ACCESS: [string, string][] = [
  ['private', 'Only members (private)'],
  ['org', 'My organization'],
  ['public', 'Everyone (public)'],
]
const YES_NO: [string, string][] = [
  ['false', 'No'],
  ['true', 'Yes'],
]

export function UserPicker(props: {
  value: string[]
  onChange: (v: string[]) => void
  single?: boolean
  exclude?: string[]
}) {
  const [q, setQ] = useState('')
  const users = useQuery({
    queryKey: ['jean-pick-users', q],
    queryFn: ({ signal }) => directoryApi.users(new URLSearchParams(q ? { q } : {}), signal),
  })
  const toggle = (name: string) =>
    props.onChange(
      props.single
        ? [name]
        : props.value.includes(name)
          ? props.value.filter((x) => x !== name)
          : [...props.value, name],
    )
  return (
    <>
      <input
        className="j-input"
        style={input}
        placeholder="Search people"
        aria-label="Search people"
        value={q}
        onChange={(e) => setQ(e.currentTarget.value)}
      />
      <div style={{ maxHeight: 190, overflow: 'auto' }}>
        {users.data?.users
          .filter((u) => !props.exclude?.includes(u.username))
          .map((u) => (
            <div
              className="j-row"
              key={u.username}
              role="button"
              tabIndex={0}
              style={{
                cursor: 'pointer',
                background: props.value.includes(u.username) ? '#d8eee0' : undefined,
              }}
              onClick={() => toggle(u.username)}
              onKeyDown={(e) => (e.key === 'Enter' ? toggle(u.username) : undefined)}
            >
              <span className="grow">{u.full_name || u.username}</span>
              <span className="j-muted">{u.username}</span>
            </div>
          ))}
      </div>
      {props.value.length ? (
        <p>
          <b>Picked:</b> {props.value.join(', ')}
        </p>
      ) : null}
    </>
  )
}

export function NewGroupDialog(props: Common) {
  const [f, setF] = useState({
    title: '',
    description: '',
    snippet: '',
    tags: '',
    access: 'private',
    invitation_only: 'false',
    view_only: 'false',
  })
  const set = (k: keyof typeof f) => (v: string) => setF((x) => ({ ...x, [k]: v }))
  const change: Change | null = f.title.trim() ? { op: 'group_create', ...f } : null
  return (
    <ChangeDialog title="New group" change={change} {...props} confirmLabel="Create group">
      <Label text="Title">
        <input
          className="j-input"
          style={input}
          value={f.title}
          onChange={(e) => set('title')(e.currentTarget.value)}
        />
      </Label>
      <Label text="Description">
        <textarea
          className="j-input"
          style={input}
          rows={2}
          value={f.description}
          onChange={(e) => set('description')(e.currentTarget.value)}
        />
      </Label>
      <Label text="Summary (up to 250 characters)">
        <input
          className="j-input"
          style={input}
          maxLength={250}
          value={f.snippet}
          onChange={(e) => set('snippet')(e.currentTarget.value)}
        />
      </Label>
      <Label text="Tags (separate with commas)">
        <input
          className="j-input"
          style={input}
          value={f.tags}
          onChange={(e) => set('tags')(e.currentTarget.value)}
        />
      </Label>
      <Label text="Who can see this group">
        <Pick label="Access" value={f.access} onChange={set('access')} options={ACCESS} />
      </Label>
      <Label text="Join by invitation only">
        <Pick
          label="Invitation only"
          value={f.invitation_only}
          onChange={set('invitation_only')}
          options={YES_NO}
        />
      </Label>
      <Label text="Members cannot share items (view only)">
        <Pick label="View only" value={f.view_only} onChange={set('view_only')} options={YES_NO} />
      </Label>
    </ChangeDialog>
  )
}

export function EditGroupDialog(props: Common & { group: GroupState }) {
  const g = props.group
  const [f, setF] = useState({
    title: g.title,
    description: g.description,
    snippet: g.snippet,
    tags: g.tags,
    access: g.access || 'private',
    invitation_only: String(g.invitation_only),
    view_only: String(g.view_only),
  })
  const set = (k: keyof typeof f) => (v: string) => setF((x) => ({ ...x, [k]: v }))
  const change: Change = { op: 'group_update', group_id: g.id, ...f }
  return (
    <ChangeDialog title="Edit group" change={change} {...props} confirmLabel="Save changes">
      <Label text="Title">
        <input
          className="j-input"
          style={input}
          value={f.title}
          onChange={(e) => set('title')(e.currentTarget.value)}
        />
      </Label>
      <Label text="Description">
        <textarea
          className="j-input"
          style={input}
          rows={2}
          value={f.description}
          onChange={(e) => set('description')(e.currentTarget.value)}
        />
      </Label>
      <Label text="Summary">
        <input
          className="j-input"
          style={input}
          maxLength={250}
          value={f.snippet}
          onChange={(e) => set('snippet')(e.currentTarget.value)}
        />
      </Label>
      <Label text="Tags">
        <input
          className="j-input"
          style={input}
          value={f.tags}
          onChange={(e) => set('tags')(e.currentTarget.value)}
        />
      </Label>
      <Label text="Who can see this group">
        <Pick label="Access" value={f.access} onChange={set('access')} options={ACCESS} />
      </Label>
      <Label text="Join by invitation only">
        <Pick
          label="Invitation only"
          value={f.invitation_only}
          onChange={set('invitation_only')}
          options={YES_NO}
        />
      </Label>
      <Label text="Members cannot share items (view only)">
        <Pick label="View only" value={f.view_only} onChange={set('view_only')} options={YES_NO} />
      </Label>
    </ChangeDialog>
  )
}

export function AddPeopleDialog(props: Common & { group: GroupState; existing: string[] }) {
  const [users, setUsers] = useState<string[]>([])
  const change: Change | null = users.length
    ? { op: 'add_to_group', usernames: users, group_id: props.group.id }
    : null
  return (
    <ChangeDialog
      title={`Add people to ${props.group.title}`}
      change={change}
      {...props}
      confirmLabel="Add people"
    >
      <UserPicker value={users} onChange={setUsers} exclude={props.existing} />
    </ChangeDialog>
  )
}

export function RemovePeopleDialog(props: Common & { group: GroupState; users: string[] }) {
  const change: Change = { op: 'group_remove', usernames: props.users, group_id: props.group.id }
  return (
    <ChangeDialog title="Remove from group" change={change} {...props} confirmLabel="Remove">
      <p>
        Remove <b>{props.users.join(', ')}</b> from <b>{props.group.title}</b>?
      </p>
    </ChangeDialog>
  )
}

export function MemberAccessDialog(props: Common & { group: GroupState; users: string[] }) {
  const [type, setType] = useState('')
  const change: Change | null = type
    ? {
        op: 'group_member_type',
        usernames: props.users,
        group_id: props.group.id,
        member_type: type,
      }
    : null
  return (
    <ChangeDialog
      title="Change access in the group"
      change={change}
      {...props}
      confirmLabel="Change access"
    >
      <p>
        For: <b>{props.users.join(', ')}</b>
      </p>
      <Label text="Access in this group">
        <Pick
          label="Access"
          value={type}
          onChange={setType}
          options={[
            ['', 'Pick one'],
            ['member', 'Member'],
            ['admin', 'Group manager'],
          ]}
        />
      </Label>
    </ChangeDialog>
  )
}

export function OwnerDialog(props: Common & { group: GroupState }) {
  const [to, setTo] = useState<string[]>([])
  const change: Change | null = to[0]
    ? { op: 'group_owner', group_id: props.group.id, transfer_to: to[0] }
    : null
  return (
    <ChangeDialog title="Change group owner" change={change} {...props} confirmLabel="Change owner">
      <p>
        Now owned by <b>{props.group.owner}</b>. Pick the new owner.
      </p>
      <UserPicker value={to} onChange={setTo} single exclude={[props.group.owner]} />
    </ChangeDialog>
  )
}

export function GroupDeleteDialog(props: Common & { group: GroupState }) {
  const change: Change = { op: 'group_delete', group_id: props.group.id }
  return (
    <ChangeDialog title="Delete group" change={change} {...props} confirmLabel="Delete group">
      <p>
        Delete <b>{props.group.title}</b>? Items shared to it stay with their owners. This cannot be
        undone.
      </p>
    </ChangeDialog>
  )
}
