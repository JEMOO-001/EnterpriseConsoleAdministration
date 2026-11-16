import type { PortalUser } from '../../../api/directory-types'

/**
 * Client-side filtering for the user combobox: match the typed text against
 * full name or username, case-insensitively. The list stays capped so the
 * listbox never renders hundreds of options at once.
 */

export const USER_LISTBOX_CAP = 50

export function filterUsers(users: PortalUser[], query: string): PortalUser[] {
  const needle = query.trim().toLowerCase()
  if (!needle) return users.slice(0, USER_LISTBOX_CAP)
  return users
    .filter(
      (user) =>
        user.username.toLowerCase().includes(needle) ||
        (user.full_name ?? '').toLowerCase().includes(needle),
    )
    .slice(0, USER_LISTBOX_CAP)
}
