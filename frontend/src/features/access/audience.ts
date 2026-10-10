import type { AuthStatus } from '../../api/auth-types.ts'
import { contentApi } from '../../api/content.ts'

export type AccessAudience =
  | { kind: 'named'; username: string }
  | { kind: 'public'; username: '' }
  | { kind: 'sign_in'; username: string }
  | { kind: 'choose_user'; username: '' }
  | { kind: 'invalid'; username: string; message: string }

export function resolveAccessAudience(
  params: URLSearchParams,
  status: AuthStatus | undefined,
): AccessAudience {
  const requested = (params.get('username') ?? '').trim()
  const selection = params.get('audience')
  if (
    params.getAll('audience').length > 1 ||
    params.getAll('username').length > 1 ||
    (selection !== null && selection !== 'public') ||
    (selection === 'public' && requested)
  )
    return {
      kind: 'invalid',
      username: requested,
      message: 'Choose a user or explicitly select the advanced public audience.',
    }
  if (selection === 'public') return { kind: 'public', username: '' }
  const current = status?.state === 'authenticated' ? status.identity?.username.trim() : undefined
  if (!current)
    return requested
      ? { kind: 'sign_in', username: requested }
      : { kind: 'choose_user', username: '' }
  return { kind: 'named', username: requested || current }
}

export function canInvestigateAudience(audience: AccessAudience) {
  return audience.kind === 'named' || audience.kind === 'public'
}

export function accessSelection(item: string, requestedUser: string, current: AccessAudience) {
  const next = new URLSearchParams({ item })
  const username = requestedUser.trim() || current.username
  if (username) next.set('username', username)
  else if (current.kind === 'public') next.set('audience', 'public')
  return next
}

export function publicAccessSelection(item: string) {
  return new URLSearchParams({ item, audience: 'public' })
}

export function readAccessForAudience(item: string, audience: AccessAudience, signal: AbortSignal) {
  if (!canInvestigateAudience(audience))
    throw new Error(
      'Choose a user or explicitly select the advanced public audience before inspecting access.',
    )
  return contentApi.access(item, audience.username, signal)
}
