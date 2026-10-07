import type { HealthOverview } from './types'

export async function fetchHealthOverview(
  signal: AbortSignal,
  refresh = false,
): Promise<HealthOverview> {
  const response = await fetch(`/api/health/overview${refresh ? '?refresh=true' : ''}`, {
    signal,
    headers: { Accept: 'application/json' },
  })
  if (!response.ok)
    throw new Error(
      'The Console backend could not complete the health check. Confirm it is running, then try again.',
    )
  return response.json() as Promise<HealthOverview>
}
