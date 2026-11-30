import { useMemo, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { peopleAdminApi, type Change, type RoleDetail } from '../../api/people-admin'
import { ChangeDialog } from './PeopleDialogs'

type Common = { writesOn: boolean; onClose: () => void; onDone: () => void }
const input = { width: '100%' } as const

function PrivilegeBox({ value, onChange }: { value: string[]; onChange: (v: string[]) => void }) {
  const [q, setQ] = useState('')
  const catalog = useQuery({ queryKey: ['jean-privileges'], queryFn: () => peopleAdminApi.privileges(), staleTime: 300_000 })
  const groups = useMemo(() => {
    const out = new Map<string, { id: string; label: string }[]>()
    for (const p of catalog.data ?? []) {
      if (q && !`${p.id} ${p.label}`.toLowerCase().includes(q.toLowerCase())) continue
      out.set(p.group, [...(out.get(p.group) ?? []), p])
    }
    return [...out.entries()]
  }, [catalog.data, q])
  const toggle = (id: string) => onChange(value.includes(id) ? value.filter((x) => x !== id) : [...value, id].sort())
  return (
    <>
      <p className="j-muted" style={{ margin: '8px 0 4px' }}>Privileges ({value.length} ticked)</p>
      <input className="j-input" style={input} placeholder="Search privileges" aria-label="Search privileges" value={q} onChange={(e) => setQ(e.currentTarget.value)} />
      {catalog.isPending ? <p role="status">Reading the privilege list from Portal…</p> : null}
      {catalog.isError ? <p role="alert">Could not read the privilege list.</p> : null}
      <div style={{ maxHeight: 220, overflow: 'auto', marginTop: 6 }}>
        {groups.map(([group, rows]) => (
          <div key={group}>
            <b style={{ display: 'block', margin: '8px 0 2px' }}>{group}</b>
            {rows.map((p) => (
              <label key={p.id} style={{ display: 'flex', gap: 8, alignItems: 'flex-start', padding: '2px 0' }} title={p.label}>
                <input type="checkbox" checked={value.includes(p.id)} onChange={() => toggle(p.id)} />
                <span style={{ fontSize: 13 }}>{p.id}<span className="j-muted"> {p.label ? `· ${p.label.slice(0, 90)}` : ''}</span></span>
              </label>
            ))}
          </div>
        ))}
      </div>
    </>
  )
}

export function NewRoleDialog(props: Common) {
  const [name, setName] = useState('')
  const [description, setDescription] = useState('')
  const [privileges, setPrivileges] = useState<string[]>([])
  const change: Change | null = name.trim() ? { op: 'role_create', title: name, description, privileges } : null
  return (
    <ChangeDialog title="New role" change={change} {...props} confirmLabel="Create role">
      <label style={{ display: 'block' }}><span className="j-muted">Name (up to 128 characters)</span><input className="j-input" style={input} value={name} onChange={(e) => setName(e.currentTarget.value)} /></label>
      <label style={{ display: 'block', marginTop: 8 }}><span className="j-muted">Description (up to 250 characters)</span><input className="j-input" style={input} maxLength={250} value={description} onChange={(e) => setDescription(e.currentTarget.value)} /></label>
      <PrivilegeBox value={privileges} onChange={setPrivileges} />
    </ChangeDialog>
  )
}

export function EditRoleDialog(props: Common & { role: RoleDetail }) {
  const [name, setName] = useState(props.role.name)
  const [description, setDescription] = useState(props.role.description)
  const [privileges, setPrivileges] = useState<string[]>(props.role.privileges)
  const change: Change = { op: 'role_update', role_id: props.role.id, title: name, description, privileges }
  return (
    <ChangeDialog title="Edit role" change={change} {...props} confirmLabel="Save changes">
      <label style={{ display: 'block' }}><span className="j-muted">Name</span><input className="j-input" style={input} value={name} onChange={(e) => setName(e.currentTarget.value)} /></label>
      <label style={{ display: 'block', marginTop: 8 }}><span className="j-muted">Description</span><input className="j-input" style={input} maxLength={250} value={description} onChange={(e) => setDescription(e.currentTarget.value)} /></label>
      {props.role.privileges_reported ? <PrivilegeBox value={privileges} onChange={setPrivileges} /> : <p className="j-muted">Portal did not report this role's privileges, so they are not editable here.</p>}
    </ChangeDialog>
  )
}

export function DeleteRoleDialog(props: Common & { role: RoleDetail }) {
  const change: Change = { op: 'role_delete', role_id: props.role.id }
  return (
    <ChangeDialog title="Delete role" change={change} {...props} confirmLabel="Delete role">
      <p>Delete <b>{props.role.name}</b>?{props.role.members.length ? ` ${props.role.members.length} people still have it; change their role first.` : ' No one has this role.'}</p>
    </ChangeDialog>
  )
}
