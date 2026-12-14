import type { AuthIdentity } from '../../api/auth-types.ts'

/**
 * What this person may use, from their own Portal role (the Console has no list of its own).
 * "admin" opens Servers, Logs, Monitoring and Activity. "people" opens People, and
 * "people:<change>" allows one kind of change there. Nothing reported means nothing offered.
 */
export type Capability = 'admin' | 'people' | `people:${string}`

export function can(identity: AuthIdentity | null | undefined, capability: Capability): boolean {
  return identity?.capabilities?.includes(capability) ?? false
}

/** The top-bar tab for each area, with the capability it needs (none means everyone). */
export const TAB_NEEDS: Record<string, Capability | null> = {
  '/home': null,
  '/items': null,
  '/problems': null,
  '/sharing': null,
  '/people': 'people',
  '/servers': 'admin',
  '/logs': 'admin',
  '/monitoring': 'admin',
}
