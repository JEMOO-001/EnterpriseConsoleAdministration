import { useMemo, useState, type ReactNode } from 'react'
import { useQuery } from '@tanstack/react-query'
import {
  peopleAdminApi,
  type Change,
  type PrivilegeInfo,
  type RoleDetail,
} from '../../api/people-admin'
import { ChangeDialog } from './PeopleDialogs'

type Common = { writesOn: boolean; onClose: () => void; onDone: () => void }

/** "portal:admin:assignToGroups" -> "Assign to groups". Portal's own id stays visible, small, underneath. */
function plainName(id: string): string {
  const last = id.split(':').pop() ?? id
  const words = last
    .replace(/([a-z0-9])([A-Z])/g, '$1 $2')
    .replace(/([A-Z]+)([A-Z][a-z])/g, '$1 $2')
    .split(' ')
    .map((w) => (w.length > 1 && w === w.toUpperCase() ? w : w.toLowerCase()))
    .join(' ')
  return words.charAt(0).toUpperCase() + words.slice(1)
}

function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <label className="j-field">
      <span>{label}</span>
      {children}
    </label>
  )
}

function PrivilegeBox({ value, onChange }: { value: string[]; onChange: (v: string[]) => void }) {
  const [q, setQ] = useState('')
  const [onlyTicked, setOnlyTicked] = useState(false)
  const [open, setOpen] = useState<string | null>(null)
  const catalog = useQuery({
    queryKey: ['jean-privileges'],
    queryFn: () => peopleAdminApi.privileges(),
    staleTime: 300_000,
  })
  const groups = useMemo(() => {
    const out = new Map<string, PrivilegeInfo[]>()
    for (const p of catalog.data ?? []) out.set(p.group, [...(out.get(p.group) ?? []), p])
    return [...out.entries()]
  }, [catalog.data])
  const needle = q.trim().toLowerCase()
  const shown = groups
    .map(([group, rows]) => ({
      group,
      all: rows,
      rows: rows.filter(
        (p) =>
          (!needle || `${p.id} ${p.label} ${plainName(p.id)}`.toLowerCase().includes(needle)) &&
          (!onlyTicked || value.includes(p.id)),
      ),
    }))
    .filter((g) => g.rows.length)
  const set = (ids: string[], on: boolean) =>
    onChange(on ? [...new Set([...value, ...ids])].sort() : value.filter((x) => !ids.includes(x)))
  const searching = needle !== '' || onlyTicked
  return (
    <section className="j-priv" aria-label="Privileges">
      <div className="j-priv-head">
        <b>Privileges</b>
        <span className="j-tag j-info">{value.length} ticked</span>
        <label className="j-priv-only">
          <input
            type="checkbox"
            checked={onlyTicked}
            onChange={(e) => setOnlyTicked(e.currentTarget.checked)}
          />{' '}
          Only ticked
        </label>
      </div>
      <input
        className="j-input"
        placeholder="Search privileges"
        aria-label="Search privileges"
        value={q}
        onChange={(e) => setQ(e.currentTarget.value)}
      />
      {catalog.isPending ? (
        <p role="status" className="j-muted">
          Reading the privilege list from Portal…
        </p>
      ) : null}
      {catalog.isError ? (
        <p role="alert" style={{ color: '#a21b1b' }}>
          Could not read the privilege list.
        </p>
      ) : null}
      <div className="j-priv-list">
        {shown.map(({ group, all, rows }) => {
          const ticked = all.filter((p) => value.includes(p.id)).length
          const isOpen = searching || open === group
          return (
            <div key={group} className="j-priv-group">
              <button
                type="button"
                className="j-priv-title"
                aria-expanded={isOpen}
                onClick={() => setOpen(open === group ? null : group)}
              >
                <span className="j-priv-arrow">{isOpen ? '▾' : '▸'}</span>
                <span className="grow">{group}</span>
                <span className={ticked ? 'j-tag j-ok' : 'j-muted'}>
                  {ticked} of {all.length}
                </span>
              </button>
              {isOpen ? (
                <div className="j-priv-rows">
                  <div className="j-priv-all">
                    <button
                      type="button"
                      className="j-link"
                      onClick={() =>
                        set(
                          all.map((p) => p.id),
                          true,
                        )
                      }
                    >
                      Tick all
                    </button>
                    <button
                      type="button"
                      className="j-link"
                      onClick={() =>
                        set(
                          all.map((p) => p.id),
                          false,
                        )
                      }
                    >
                      Clear
                    </button>
                  </div>
                  {rows.map((p) => (
                    <label key={p.id} className="j-priv-row" title={p.label || p.id}>
                      <input
                        type="checkbox"
                        checked={value.includes(p.id)}
                        onChange={() => set([p.id], !value.includes(p.id))}
                      />
                      <span>
                        <b>{plainName(p.id)}</b>
                        {p.label ? <span className="j-muted j-clamp">{p.label}</span> : null}
                        <code>{p.id}</code>
                      </span>
                    </label>
                  ))}
                </div>
              ) : null}
            </div>
          )
        })}
        {!catalog.isPending && !shown.length ? <p className="j-muted">Nothing matches.</p> : null}
      </div>
    </section>
  )
}

/** Pre-fills the privileges of a role Portal already has, so only the extras need ticking. */
function CopyFromRole({ onPick }: { onPick: (r: RoleDetail) => void }) {
  const options = useQuery({
    queryKey: ['jean-options'],
    queryFn: () => peopleAdminApi.options(),
    staleTime: 60_000,
  })
  const [id, setId] = useState('')
  const [state, setState] = useState<'idle' | 'busy' | 'none' | 'error'>('idle')
  const [why, setWhy] = useState('')
  const [done, setDone] = useState('')
  const pick = async (next: string) => {
    setId(next)
    setDone('')
    if (!next) return setState('idle')
    setState('busy')
    try {
      const r = await peopleAdminApi.role(next, false)
      if (!r.privileges_reported) return setState('none')
      onPick(r)
      setDone(
        r.source === 'esri_default'
          ? `${r.privileges.length} privileges copied from ${r.name}: default set per Esri 11.4 docs (Portal does not report built-in roles). Check the list below.`
          : `${r.privileges.length} privileges copied from ${r.name}. Tick or clear more below.`,
      )
      setState('idle')
    } catch (e) {
      setWhy(e instanceof Error ? e.message.replace(/[.\s]+$/, '') : '')
      setState('error')
    }
  }
  return (
    <div className="j-copy">
      <Field label="Start from an existing role (optional)">
        <select
          className="j-input"
          aria-label="Select from existing roles"
          value={id}
          onChange={(e) => void pick(e.currentTarget.value)}
        >
          <option value="">Start empty</option>
          {(options.data?.roles ?? []).map((r) => (
            <option key={r.id} value={r.id}>
              {r.name}
            </option>
          ))}
        </select>
      </Field>
      {state === 'busy' ? (
        <p role="status" className="j-muted">
          Reading that role from Portal…
        </p>
      ) : null}
      {state === 'none' ? (
        <p className="j-muted">
          Portal does not report this role's privileges and no documented default exists for it.
          Nothing was copied.
        </p>
      ) : null}
      {state === 'error' ? (
        <p role="alert" style={{ color: '#a21b1b' }}>
          Could not read that role{why ? `: ${why}` : ''}. Your ticked privileges were not changed.
        </p>
      ) : null}
      {done ? (
        <p role="status" className="j-copy-done">
          {done}
        </p>
      ) : null}
    </div>
  )
}

export function NewRoleDialog(props: Common) {
  const [name, setName] = useState('')
  const [description, setDescription] = useState('')
  const [privileges, setPrivileges] = useState<string[]>([])
  const change: Change | null = name.trim()
    ? { op: 'role_create', title: name, description, privileges }
    : null
  return (
    <ChangeDialog title="New role" change={change} {...props} confirmLabel="Create role" wide>
      <div className="j-two">
        <Field label="Name">
          <input
            className="j-input"
            maxLength={128}
            value={name}
            onChange={(e) => setName(e.currentTarget.value)}
          />
        </Field>
        <Field label="Description">
          <input
            className="j-input"
            maxLength={250}
            value={description}
            onChange={(e) => setDescription(e.currentTarget.value)}
          />
        </Field>
      </div>
      <CopyFromRole onPick={(r) => setPrivileges([...r.privileges].sort())} />
      <PrivilegeBox value={privileges} onChange={setPrivileges} />
    </ChangeDialog>
  )
}

export function EditRoleDialog(props: Common & { role: RoleDetail }) {
  const [name, setName] = useState(props.role.name)
  const [description, setDescription] = useState(props.role.description)
  const [privileges, setPrivileges] = useState<string[]>(props.role.privileges)
  const change: Change = {
    op: 'role_update',
    role_id: props.role.id,
    title: name,
    description,
    privileges,
  }
  return (
    <ChangeDialog title="Edit role" change={change} {...props} confirmLabel="Save changes" wide>
      <div className="j-two">
        <Field label="Name">
          <input
            className="j-input"
            value={name}
            onChange={(e) => setName(e.currentTarget.value)}
          />
        </Field>
        <Field label="Description">
          <input
            className="j-input"
            maxLength={250}
            value={description}
            onChange={(e) => setDescription(e.currentTarget.value)}
          />
        </Field>
      </div>
      {props.role.privileges_reported ? (
        <>
          <CopyFromRole
            onPick={(r) => setPrivileges([...new Set([...privileges, ...r.privileges])].sort())}
          />
          <PrivilegeBox value={privileges} onChange={setPrivileges} />
        </>
      ) : (
        <p className="j-muted">
          Portal did not report this role's privileges, so they are not editable here.
        </p>
      )}
    </ChangeDialog>
  )
}

export function DeleteRoleDialog(props: Common & { role: RoleDetail }) {
  const change: Change = { op: 'role_delete', role_id: props.role.id }
  return (
    <ChangeDialog title="Delete role" change={change} {...props} confirmLabel="Delete role">
      <p>
        Delete <b>{props.role.name}</b>?
        {props.role.members.length
          ? ` ${props.role.members.length} people still have it; change their role first.`
          : ' No one has this role.'}
      </p>
    </ChangeDialog>
  )
}
