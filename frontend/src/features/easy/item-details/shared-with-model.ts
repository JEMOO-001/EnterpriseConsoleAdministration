import type { PortalGroup } from '../../../api/directory-types'
import type { ItemSharingReport } from '../../../api/item-sharing'

/**
 * Pure model for the "Shared with" card: merge the item's sharing groups
 * with the signed-in user's own group list (one call, no per-group fetch
 * storm) plus any per-group detail fetched for groups the list missed.
 * A group the Console could not describe at all still appears by title —
 * an unknown owner is a dash, never a guessed name.
 */

export interface SharedGroupRow {
  id: string
  title: string
  owner: string | null
  memberCount: number | null
  /** The signed-in user's membership, when the listing established it. */
  memberType: PortalGroup['member_type']
  /** True when the signed-in user owns, administers, or belongs to the group. */
  isMember: boolean
  /** True when no source described this group beyond its title. */
  unknown: boolean
}

export interface SharedWithModel {
  rows: SharedGroupRow[]
  /** One line stating the audience: everyone, the organization, or nobody else. */
  audience: string
}

function rowFromGroup(group: PortalGroup): SharedGroupRow {
  const memberType = group.member_type
  return {
    id: group.id,
    title: group.title,
    owner: group.owner,
    memberCount: group.member_count,
    memberType,
    isMember: memberType === 'owner' || memberType === 'admin' || memberType === 'member',
    unknown: false,
  }
}

function audienceLine(sharing: ItemSharingReport): string {
  if (sharing.sharing === 'public') return 'Shared with Everyone (Public)'
  if (sharing.sharing === 'org') return 'Shared with the Organization'
  if (sharing.groups.length === 0) return 'Not shared with anyone'
  return 'Not shared with Everyone or the Organization'
}

/**
 * Build the card's rows. `mine` is the signed-in user's group list (one
 * call); `details` covers groups the list missed (one call each, bounded by
 * the missing count). Groups found nowhere keep their title from the
 * sharing report.
 */
export function buildSharedWith(
  sharing: ItemSharingReport,
  mine: PortalGroup[] | null,
  details: PortalGroup[],
): SharedWithModel {
  const byId = new Map<string, PortalGroup>()
  for (const group of mine ?? []) byId.set(group.id, group)
  for (const group of details) byId.set(group.id, group)
  const rows = sharing.groups.map((shared) => {
    const known = byId.get(shared.id)
    if (known) return rowFromGroup(known)
    return {
      id: shared.id,
      title: shared.title,
      owner: null,
      memberCount: null,
      memberType: null,
      isMember: false,
      unknown: true,
    }
  })
  return { rows, audience: audienceLine(sharing) }
}

/**
 * Ids of shared groups the mine list did not cover, so per-group detail is
 * the fallback for them. While the list is still loading (`mine` null, not
 * failed) nothing is missing yet — wait for it. Once the list has failed,
 * every shared group is missing: per-group detail becomes the only source,
 * instead of silently showing the groups with dashes.
 */
export function missingGroupIds(
  shared: { id: string }[],
  mine: PortalGroup[] | null,
  mineUnavailable: boolean,
): string[] {
  if (mine === null) return mineUnavailable ? shared.map((group) => group.id) : []
  const known = new Set(mine.map((group) => group.id))
  return shared.filter((group) => !known.has(group.id)).map((group) => group.id)
}

/** Pill label for the sharing level: "Private", "Public", "Organization", or "Shared with N groups". */
/**
 * Sharing is not health, so its pill must not always be green: a Private
 * or Unknown level is a neutral grey pill, only a level that actually
 * shares the item is green.
 */
export function sharingPillStatus(label: string): 'ok' | 'unknown' {
  return label === 'Private' || label === 'Unknown' ? 'unknown' : 'ok'
}

export function sharingLabel(sharing: ItemSharingReport): string {
  if (sharing.sharing === 'public') return 'Public'
  if (sharing.sharing === 'org') return 'Organization'
  if (sharing.sharing === 'private') return 'Private'
  if (sharing.sharing === 'unknown') return 'Unknown'
  if (sharing.groups.length === 0) return 'Shared'
  if (sharing.groups.length === 1) return 'Shared with 1 group'
  return `Shared with ${sharing.groups.length} groups`
}

/** "2 groups — AirPorts · Lakes Sector", or "Private" when nothing is shared. */
export function groupAccessWords(groups: { title: string }[]): string {
  if (groups.length === 0) return 'Private'
  if (groups.length === 1) return `1 group — ${groups[0].title}`
  return `${groups.length} groups — ${groups.map((group) => group.title).join(' · ')}`
}
