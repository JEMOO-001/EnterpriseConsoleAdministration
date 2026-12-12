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
  // Both paths go through consoleResult, so a failed read surfaces the backend's safe
  // detail and its console trace reference instead of a fixed generic message.
  return consoleResult<HealthOverview>(response, {
    activity: false,
    fallbackMessage: refresh
      ? 'The Console could not refresh the Portal checks. Try again.'
      : 'The Console backend could not complete the health check. Confirm it is running, then try again.',
  })
}
