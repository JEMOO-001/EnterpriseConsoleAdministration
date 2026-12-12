import type { AccessReport } from '../../api/content-types'

export type AccessStatus = 'seen' | 'not_seen' | 'unknown'

export interface Explained {
  status: AccessStatus
  /** The word shown on the row and the graph card. */
  word: 'Seen' | 'Not seen' | 'Cannot tell'
  /** One plain sentence saying why, always present. */
  reason: string
  /** Short form for a graph card. */
  short: string
}

type Step = AccessReport['steps'][number]

const isAddress = (step: Step) => step.node_key.startsWith('url:') || /^https?:\/\//i.test(step.title)

/**
 * Turn one access step into Seen / Not seen / Cannot tell, with the reason in plain words.
 *
 * The backend reports "unknown" wherever it refuses to assume: an address that is not an item, an
 * item whose group list it could not read, an organization it could not compare. Most of those can
 * still be settled from what Portal did report, so this does that, and keeps "Cannot tell" only
 * where the evidence really is missing — always with the one line that says what is missing.
 */
export function explainStep(step: Step): Explained {
  const sharing = step.observed_sharing ?? 'unknown'

  if (step.finding === 'sharing_allows') {
    return {
      status: 'seen',
      word: 'Seen',
      reason:
        sharing === 'public'
          ? 'Shared with everyone, so this person can open it.'
          : step.matched_groups.length > 0
            ? `Shared with ${step.matched_groups.map((group) => group.title).join(', ')}, which this person belongs to.`
            : 'Portal reports this person can reach it through the item’s own sharing.',
      short: 'has access',
    }
  }

  if (step.finding === 'sharing_blocks') {
    return {
      status: 'not_seen',
      word: 'Not seen',
      reason: 'Portal reported sharing that does not reach this person.',
      short: 'no access',
    }
  }

  if (isAddress(step)) {
    if (step.service_probe === 'responding')
      return {
        status: 'seen',
        word: 'Seen',
        reason:
          'This is a service address rather than an item, and the service answered when checked. Checked as the Console, not as this person.',
        short: 'answers',
      }
    if (step.service_probe === 'blocked')
      return {
        status: 'not_seen',
        word: 'Not seen',
        reason:
          'This is a service address rather than an item, and it did not answer when checked. That is a service problem, not a sharing one.',
        short: 'no answer',
      }
    return {
      status: 'unknown',
      word: 'Cannot tell',
      reason:
        'This is a service address on another server, not an item in this Portal, so its sharing is not reported and the address was not checked.',
      short: 'not checked',
    }
  }

  if (sharing === 'public')
    return {
      status: 'seen',
      word: 'Seen',
      reason: 'Shared with everyone, so this person can open it.',
      short: 'has access',
    }

  if (sharing === 'private')
    return {
      status: 'not_seen',
      word: 'Not seen',
      reason:
        'Private: only its owner can open it, and this person is not the owner. Administrator privileges were not evaluated.',
      short: 'no access',
    }

  if (sharing === 'shared') {
    if (step.group_evidence === 'observed' && !step.groups_truncated)
      return {
        status: 'not_seen',
        word: 'Not seen',
        reason:
          'Shared only with groups, and Portal’s list of this item’s groups contains none of this person’s groups.',
        short: 'no access',
      }
    return {
      status: 'unknown',
      word: 'Cannot tell',
      reason:
        step.group_evidence === 'unavailable'
          ? 'Shared with groups, and Portal did not report which groups, so this cannot be settled here.'
          : 'Shared with groups, and Portal’s group list for this item is incomplete, so this cannot be settled here.',
      short: 'groups unread',
    }
  }

  if (sharing === 'org')
    return {
      status: 'unknown',
      word: 'Cannot tell',
      reason:
        'Organization sharing, and Portal did not confirm that this person is in this Portal’s organization.',
      short: 'org unknown',
    }

  return {
    status: 'unknown',
    word: 'Cannot tell',
    reason:
      step.evidence ||
      'Portal did not report this item’s sharing, so this cannot be settled here.',
    short: 'sharing unread',
  }
}

/** Counts for a header line: how many are settled each way, and how many are not. */
export function statusCounts(steps: Step[]) {
  let seen = 0
  let notSeen = 0
  let unknown = 0
  for (const step of steps) {
    const { status } = explainStep(step)
    if (status === 'seen') seen += 1
    else if (status === 'not_seen') notSeen += 1
    else unknown += 1
  }
  return { seen, notSeen, unknown }
}
