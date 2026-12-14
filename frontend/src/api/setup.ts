import { consoleResult } from './session-read.ts'

/** Console setup kept on this machine: Portal address, session length, Server and gateway addresses. */
export type SessionPreset = 'short' | 'workday' | 'browser'

export interface SessionLength {
  idle_minutes: number
  max_hours: number
  preset: SessionPreset | 'custom'
  source: 'app-store' | 'environment' | 'default'
}

export interface SetupTarget {
  key: string
  kind: 'server' | 'gateway'
  label: string
  public_url: string
  admin_url?: string | null
}

export interface SetupStatus {
  configured: boolean
  portal_url: string
  saved_portal_url: string | null
  source: string
  restart_needed: boolean
  session: SessionLength
  targets: SetupTarget[]
  saved_targets: SetupTarget[]
  environment_overrides: string[]
}

const READ_HEADERS = { Accept: 'application/json', 'X-Console-Request': '1' }

export async function readSetupStatus(signal: AbortSignal): Promise<SetupStatus> {
  const response = await fetch('/api/setup/status', { signal, headers: READ_HEADERS })
  return consoleResult<SetupStatus>(response, {
    activity: false,
    fallbackMessage: 'Could not read setup from the Console backend. Confirm it is running.',
  })
}

async function put(path: string, body: unknown, fallbackMessage: string): Promise<SetupStatus> {
  const response = await fetch(path, {
    method: 'PUT',
    headers: { ...READ_HEADERS, 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  return consoleResult<SetupStatus>(response, { activity: false, fallbackMessage })
}

export const setupApi = {
  savePortal: (portalUrl: string) =>
    put('/api/setup', { portal_url: portalUrl }, 'Could not save. Enter a full https address.'),
  saveSession: (preset: SessionPreset) =>
    put('/api/setup/session', { preset }, 'Could not save the session length.'),
  saveTargets: (targets: SetupTarget[]) =>
    put('/api/setup/targets', { targets }, 'Could not save the addresses. Check each entry.'),
}
