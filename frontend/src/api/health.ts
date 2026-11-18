import type { HealthOverview } from './types'
import { boundedSignal, consoleResult } from './session-read.ts'

export async function fetchHealthOverview(
  signal: AbortSignal,
  refresh = false,
): Promise<HealthOverview> {
  const response = await fetch(`/api/health/overview${refresh ? '?refresh=true' : ''}`, {
    signal: boundedSignal(signal),
    headers: { Accept: 'application/json' },
  })
  if (refresh)
    return consoleResult<HealthOverview>(response, {
      activity: false,
      fallbackMessage: 'The Console could not refresh the Portal checks. Try again.',
    })
  if (!response.ok)
    throw new Error(
      'The Console backend could not complete the health check. Confirm it is running, then try again.',
    )
  return response.json() as Promise<HealthOverview>
}
