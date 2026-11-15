import type { PortalGroup, PortalUser } from '../../api/directory-types'

/** What a picker row shows: name first, then owner, access, membership and member count. */
export function groupOptionLabel(group: PortalGroup): string {
  const parts = [`${group.title} — ${group.owner} · ${group.access}`]
  if (group.member_type) parts.push(group.member_type)
  if (group.member_count !== null) {
    parts.push(`${group.member_count} ${group.member_count === 1 ? 'member' : 'members'}`)
  }
  return parts.join(' · ')
}

/** What a picker row shows for a user: full name when Portal reported one, else the username. */
export function userOptionLabel(user: PortalUser): string {
  return user.full_name ? `${user.full_name} (${user.username})` : user.username
}
