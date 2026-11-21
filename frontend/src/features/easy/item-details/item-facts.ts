/**
 * Display text for one item fact the Console may not know. A fact that is
 * genuinely absent (root folder) is a dash; a fact the Console failed to
 * load is named as a failure, never shown as absent.
 */
export function folderText(folder: string | null): string {
  if (folder === null) return 'Could not load'
  if (folder === '') return '—'
  return folder
}

/**
 * One plain-language summary for the item header: what the signed-in
 * user can (or cannot) reach, how many groups share the item, and how
 * many of its dependencies were verified. One sentence, no pills.
 */
export function buildItemSummary({
  itemType,
  username,
  verdict,
  groupCount,
  verifiedDependencies,
  totalDependencies,
}: {
  itemType: string
  username: string
  /** Null while the user trace is still loading — no verdict yet. */
  verdict: 'blocked' | 'can_reach' | 'incomplete' | null
  groupCount: number
  verifiedDependencies: number
  totalDependencies: number
}): string {
  const groups = `${groupCount} ${groupCount === 1 ? 'group' : 'groups'}`
  const verified = `${verifiedDependencies} of ${totalDependencies} dependencies verified`
  if (verdict === 'blocked')
    return `${username} cannot reach this ${itemType}; shared with ${groups}, ${verified}.`
  if (verdict === 'can_reach')
    return `${username} can reach this ${itemType} and its dependencies; shared with ${groups}, ${verified}.`
  return `Sharing for ${username} could not be fully checked; shared with ${groups}, ${verified}.`
}
