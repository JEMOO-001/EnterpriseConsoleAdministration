import type { AuthStatus } from './auth-types'
import { boundedSignal } from './session-read.ts'

async function result(response: Response): Promise<AuthStatus> {
  if (!response.ok) {
    let message = 'The Console could not connect. Confirm the backend is running and try again.'
    try {
      const body = (await response.json()) as { detail?: unknown }
      if (typeof body.detail === 'string') message = body.detail
    } catch {
      // Preserve the recovery message when a gateway returns a non-JSON response.
    }
    throw new Error(message)
  }
  return response.json() as Promise<AuthStatus>
}

export const authApi = {
  session: async (signal?: AbortSignal) =>
    result(
      await fetch('/api/auth/session', {
        signal: signal === undefined ? undefined : boundedSignal(signal),
        credentials: 'same-origin',
        headers: { Accept: 'application/json', 'X-Console-Request': '1' },
      }),
    ),
  change: async (
    action: 'login' | 'logout' | 'anonymous',
    credentials?: { username: string; password: string },
  ) => {
    const session = await authApi.session()
    return result(
      await fetch(`/api/auth/${action}`, {
        method: 'POST',
        credentials: 'same-origin',
        headers: {
          Accept: 'application/json',
          'Content-Type': 'application/json',
          'X-CSRF-Token': session.csrf_token,
        },
        body: JSON.stringify(credentials ?? {}),
      }),
    )
  },
}
