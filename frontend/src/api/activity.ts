import { consoleResult } from './session-read.ts'

/** The Console's own record of changes, shared by everyone who signs in to this Console. */
export type ActivityArea = 'people' | 'groups' | 'roles' | 'settings'

export interface ActivityEvent {
  id: string
  occurred_at: string
  actor: string
  area: ActivityArea
  action: string
  target: string
  outcome: 'done' | 'partial' | 'failed'
  detail: string
}

export interface ActivityPage {
  events: ActivityEvent[]
  limited: boolean
}

export async function readActivity(
  area: ActivityArea | null,
  signal: AbortSignal,
): Promise<ActivityPage> {
  const query = area ? `?area=${area}` : ''
  const response = await fetch(`/api/activity${query}`, {
    signal,
    headers: { Accept: 'application/json', 'X-Console-Request': '1' },
  })
  return consoleResult<ActivityPage>(response, {
    activity: false,
    fallbackMessage: 'Could not read the activity record from the Console backend.',
  })
}
