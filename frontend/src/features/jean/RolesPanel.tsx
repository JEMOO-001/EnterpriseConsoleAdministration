import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { readRoles, saveRoles, type ConsoleRole, type ListedRole } from '../../api/roles'
import { Card, Tag } from './kit'
import { ROLE_WORDS, withoutPerson, withPerson } from './roles-model'

const KEY = ['jean-roles']

/** Settings > Team: who may make changes through this Console. Edited from this machine only. */
export function RolesPanel() {
  const client = useQueryClient()
  const roles = useQuery({
    queryKey: KEY,
    queryFn: ({ signal }) => readRoles(signal),
    retry: false,
  })
  const save = useMutation({
    mutationFn: saveRoles,
    onSuccess: (view) => client.setQueryData(KEY, view),
  })
  const [name, setName] = useState('')
  const [role, setRole] = useState<ConsoleRole>('viewer')
  const data = roles.data
  const update = (next: { default: ConsoleRole; users: ListedRole[] }) => save.mutate(next)
  return (
    <Card>
      <h2 style={{ marginTop: 0 }}>Team</h2>
      <p className="j-muted">
        Everyone signs in with their own Portal account. Here you choose who can also make changes
        through this Console. Portal still decides what each person may do there.
      </p>
      {roles.isError ? <p role="alert">{roles.error.message}</p> : null}
      {data ? (
        <>
          <p>
            You are{' '}
            <Tag tone={data.mine === 'operator' ? 'ok' : 'warn'}>{ROLE_WORDS[data.mine]}</Tag>
          </p>
          <p>
            <label>
              Anyone not listed below{' '}
              <select
                value={data.default}
                disabled={save.isPending}
                onChange={(event) =>
                  update({ default: event.target.value as ConsoleRole, users: data.users })
                }
              >
                <option value="operator">{ROLE_WORDS.operator}</option>
                <option value="viewer">{ROLE_WORDS.viewer}</option>
              </select>
            </label>
          </p>
          {data.users.map((entry) => (
            <div className="j-row" key={entry.username}>
              <div className="grow">
                <strong>{entry.username}</strong>
              </div>
              <select
                aria-label={`Role of ${entry.username}`}
                value={entry.role}
                disabled={save.isPending}
                onChange={(event) =>
                  update({
                    default: data.default,
                    users: withPerson(
                      data.users,
                      entry.username,
                      event.target.value as ConsoleRole,
                    ),
                  })
                }
              >
                <option value="operator">{ROLE_WORDS.operator}</option>
                <option value="viewer">{ROLE_WORDS.viewer}</option>
              </select>
              <button
                type="button"
                className="j-btn2"
                disabled={save.isPending}
                onClick={() =>
                  update({
                    default: data.default,
                    users: withoutPerson(data.users, entry.username),
                  })
                }
              >
                Remove
              </button>
            </div>
          ))}
          <form
            className="j-row"
            onSubmit={(event) => {
              event.preventDefault()
              if (!name.trim()) return
              update({ default: data.default, users: withPerson(data.users, name, role) })
              setName('')
            }}
          >
            <input
              className="j-input"
              aria-label="Portal username"
              placeholder="Portal username"
              value={name}
              maxLength={128}
              onChange={(event) => setName(event.target.value)}
            />
            <select
              aria-label="Role for the new person"
              value={role}
              onChange={(event) => setRole(event.target.value as ConsoleRole)}
            >
              <option value="viewer">{ROLE_WORDS.viewer}</option>
              <option value="operator">{ROLE_WORDS.operator}</option>
            </select>
            <button type="submit" className="j-btn" disabled={!name.trim() || save.isPending}>
              Add
            </button>
          </form>
        </>
      ) : null}
      {save.isError ? <p role="alert">{save.error.message}</p> : null}
      {save.isSuccess ? <p role="status">Saved.</p> : null}
      <p className="j-muted">
        Saved on this machine, and only changeable from this machine. Usernames must match Portal
        exactly.
      </p>
    </Card>
  )
}
