import type { HealthOverview } from './types'
import { boundedSignal } from './session-read.ts'

export async function fetchHealthOverview(
  signal: AbortSignal,
  refresh = false,
): Promise<HealthOverview> {
  const response = await fetch(`/api/health/overview${refresh ? '?refresh=true' : ''}`, {
    signal: boundedSignal(signal),
    headers: { Accept: 'application/json' },
  })
  if (!response.ok)
    throw new Error(
      'The Console backend could not complete the health check. Confirm it is running, then try again.',
    )
  return response.json() as Promise<HealthOverview>
}
