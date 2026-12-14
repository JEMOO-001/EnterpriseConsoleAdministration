import { consoleResult } from './session-read.ts'

/** Console roles: who may start a change through this Console. */
export type ConsoleRole = 'viewer' | 'operator'

export interface ListedRole {
  username: string
  role: ConsoleRole
}

export interface RolesView {
  mine: ConsoleRole
  default: ConsoleRole
  users: ListedRole[]
}

const HEADERS = { Accept: 'application/json', 'X-Console-Request': '1' }

export async function readRoles(signal: AbortSignal): Promise<RolesView> {
  const response = await fetch('/api/console-roles', { signal, headers: HEADERS })
  return consoleResult<RolesView>(response, {
    activity: false,
    fallbackMessage: 'Could not read roles from the Console backend.',
  })
}

export async function saveRoles(next: Omit<RolesView, 'mine'>): Promise<RolesView> {
  const response = await fetch('/api/console-roles', {
    method: 'PUT',
    headers: { ...HEADERS, 'Content-Type': 'application/json' },
    body: JSON.stringify(next),
  })
  return consoleResult<RolesView>(response, {
    activity: false,
    fallbackMessage:
      'Could not save. Roles can only be changed from the machine running the Console.',
  })
}
