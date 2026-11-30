import { authApi } from './auth'

export type ChangeOp =
  | 'create_user'
  | 'import_users'
  | 'change_role'
  | 'add_to_group'
  | 'reset_password'
  | 'disable'
  | 'enable'
  | 'delete_user'
  | 'change_type'

export interface Change {
  op: ChangeOp
  username?: string
  usernames?: string[]
  group_id?: string
  role?: string
  user_type?: string
  first_name?: string
  last_name?: string
  email?: string
  password?: string
  csv_text?: string
  transfer_to?: string
}

export interface PlanStep {
  label: string
  method: string
  path: string
}
export interface PlanRow {
  username: string
  name: string
  email: string
  role: string
  user_type: string
  notes: string[]
  errors: string[]
}
export interface Plan {
  ok: boolean
  errors: string[]
  notes: string[]
  before: string
  after: string
  steps: PlanStep[]
  rows: PlanRow[]
  token: string
}
export interface Member {
  role: string | null
  role_id: string | null
  user_type: string | null
  disabled: boolean | null
}
export interface ApplyResult {
  done: string[]
  failed: string[]
  member?: Member | null
}
export interface Options {
  roles: { id: string; name: string }[]
  user_types: { id: string; name: string; role_ids: string[] }[]
  writes_enabled: boolean
}
export interface Ownership {
  items: number
  groups: number
  capped: boolean
}

async function read<T>(response: Response): Promise<T> {
  if (response.ok) return (await response.json()) as T
  let message = 'Portal or the Console refused this.'
  try {
    const body = (await response.json()) as { detail?: unknown; message?: unknown }
    if (typeof body.detail === 'string') message = body.detail
    else if (typeof body.message === 'string') message = body.message
  } catch {
    /* keep the plain message */
  }
  throw new Error(message)
}

async function post<T>(path: string, body: unknown, method = 'POST'): Promise<T> {
  const session = await authApi.session()
  return read<T>(
    await fetch(path, {
      method,
      credentials: 'same-origin',
      headers: { Accept: 'application/json', 'Content-Type': 'application/json', 'X-CSRF-Token': session.csrf_token },
      body: JSON.stringify(body),
    }),
  )
}

export const peopleAdminApi = {
  options: async (): Promise<Options> =>
    read<Options>(await fetch('/api/people-admin/options', { credentials: 'same-origin', headers: { Accept: 'application/json' } })),
  member: async (username: string): Promise<Member> =>
    read<Member>(
      await fetch(`/api/people-admin/member?${new URLSearchParams({ username })}`, {
        credentials: 'same-origin',
        headers: { Accept: 'application/json' },
      }),
    ),
  ownership: async (username: string): Promise<Ownership> =>
    read<Ownership>(
      await fetch(`/api/people-admin/ownership?${new URLSearchParams({ username })}`, {
        credentials: 'same-origin',
        headers: { Accept: 'application/json' },
      }),
    ),
  preview: (change: Change) => post<Plan>('/api/people-admin/preview', change),
  apply: (change: Change, token: string) =>
    post<ApplyResult>('/api/people-admin/apply', { change, token, confirmed: true }),
  setSwitch: (enabled: boolean) => post<{ writes_enabled: boolean }>('/api/people-admin/switch', { enabled }, 'PUT'),
}
