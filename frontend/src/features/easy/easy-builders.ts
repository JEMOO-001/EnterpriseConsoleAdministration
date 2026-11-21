import type { AlertsStatus } from '../../api/alerts.ts'
import type { AccessReport, DependencyReport, ItemDetail } from '../../api/content-types.ts'
import type { ItemSharingReport } from '../../api/item-sharing.ts'
import type { IncidentOpenings } from '../../api/incident-contract.ts'
import type { TraceSummary } from '../../api/operations-types.ts'
import type { HealthOverview, HealthStatus } from '../../api/types.ts'
import type { UserAccessTrace } from '../../api/user-trace.ts'
import { normaliseServiceUrl, serviceUrlBase, shortNodeTitle } from './item-details/graph-model.ts'

export type EasyStatus = 'ok' | 'check' | 'broken' | 'unknown'

/**
 * Health status → the Console's one vocabulary: Responding / Blocked /
 * Not checked. A degraded check is not a fourth state ("needs checking");
 * it is Not checked — the Console cannot say the check is responding, and
 * it cannot say it is blocked either.
 */
export function healthToEasy(status: HealthStatus): EasyStatus {
  if (status === 'healthy') return 'ok'
  if (status === 'down') return 'broken'
  return 'unknown'
}

/**
 * Short host for a health-check endpoint, so a card shows
 * "Portal · portal.example.com" instead of a full raw URL. The full
 * endpoint stays in the tooltip of the element that shows it.
 */
export function endpointHost(endpoint: string): string {
  try {
    return new URL(endpoint).hostname
  } catch {
    return endpoint
  }
}

export function timeOfDay(iso: string | null): string {
  if (!iso) return ''
  const date = new Date(iso)
  if (!Number.isFinite(date.getTime())) return ''
  return date.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })
}

const SHORT_MONTHS = [
  'Jan',
  'Feb',
  'Mar',
  'Apr',
  'May',
  'Jun',
  'Jul',
  'Aug',
  'Sep',
  'Oct',
  'Nov',
  'Dec',
]

/** Absolute short date for created/modified times ("12 Nov 2026"); "" when unknown. */
export function formatShortDate(ms: number | null): string {
  if (ms === null || !Number.isFinite(ms)) return ''
  const date = new Date(ms)
  if (!Number.isFinite(date.getTime())) return ''
  return `${date.getDate()} ${SHORT_MONTHS[date.getMonth()]} ${date.getFullYear()}`
}

export function relativeTime(iso: string | null): string {
  if (!iso) return ''
  const date = new Date(iso)
  if (!Number.isFinite(date.getTime())) return ''
  const seconds = Math.max(0, Math.floor((Date.now() - date.getTime()) / 1000))
  if (seconds < 60) return 'just now'
  if (seconds < 3600) {
    const minutes = Math.floor(seconds / 60)
    return `${minutes} minute${minutes === 1 ? '' : 's'} ago`
  }
  const today = new Date()
  const sameDay = date.toDateString() === today.toDateString()
  if (sameDay) return timeOfDay(iso)
  const yesterday = new Date(today)
  yesterday.setDate(today.getDate() - 1)
  if (date.toDateString() === yesterday.toDateString()) return 'Yesterday'
  return date.toLocaleDateString([], { month: 'short', day: 'numeric' })
}

export function sharingWords(sharing: string, groups: { id: string; title: string }[]): string {
  if (sharing === 'unknown') return 'Sharing unknown'
  if (sharing === 'private') return 'Nobody (Private)'
  if (sharing === 'public') return 'Shared with Everyone (Public)'
  if (sharing === 'org') return 'Shared with Everyone (Organization)'
  if (groups.length === 0) return 'Shared'
  if (groups.length === 1) return `Shared with 1 group (${groups[0].title})`
  return `Shared with ${groups.length} groups`
}

export interface EasyProblem {
  id: string
  severity: 'broken' | 'check'
  sentence: string
  detail: string
  foundLabel: string
  nextStep: string
  investigateTo: string
  investigateLabel: string
}

function problemFromCheck(check: HealthOverview['checks'][number]): EasyProblem {
  const broken = check.status === 'down'
  return {
    id: `health-${check.id}`,
    severity: broken ? 'broken' : 'check',
    sentence: check.message || `${check.name} is not responding.`,
    detail: `${check.name} · ${check.endpoint}`,
    foundLabel: `Checked ${relativeTime(check.checked_at)}`,
    nextStep: check.next_step ?? 'Open Investigate to work through the cause.',
    investigateTo: '/investigate',
    investigateLabel: 'Investigate',
  }
}

function problemFromAlert(rule: AlertsStatus['rules'][number]): EasyProblem | null {
  if (!rule.active_alert) return null
  return {
    id: `alert-${rule.probe}`,
    severity: 'broken',
    sentence: `The ${rule.probe === 'portal' ? 'Portal' : 'Sharing API'} check has been down repeatedly, so an alert is open.`,
    detail: `Alert opened ${relativeTime(rule.active_since)}`,
    foundLabel: `Active since ${relativeTime(rule.active_since)}`,
    nextStep: 'Open Investigate to work through the cause.',
    investigateTo: '/investigate',
    investigateLabel: 'Investigate',
  }
}

function problemFromOpening(opening: IncidentOpenings['members'][number]): EasyProblem {
  return {
    id: `incident-${opening.id}`,
    severity: 'broken',
    sentence: `An incident is open for the ${opening.probe ?? 'Portal'} check.`,
    detail: `Opened ${relativeTime(opening.opened_at)}`,
    foundLabel: `Opened ${relativeTime(opening.opened_at)}`,
    nextStep: 'Open Investigate to work through the cause.',
    investigateTo: '/investigate',
    investigateLabel: 'Investigate',
  }
}

const severityRank = { broken: 0, check: 1 }

/** Worst first: broken before check. No endpoint ranks problems, so this is the rule. */
export function buildProblems(
  overview: HealthOverview | undefined,
  alerts: AlertsStatus | undefined,
  openings: IncidentOpenings | undefined,
): EasyProblem[] {
  const problems: EasyProblem[] = []
  if (overview) {
    for (const check of overview.checks) {
      if (check.status !== 'healthy') problems.push(problemFromCheck(check))
    }
  }
  if (alerts) {
    for (const rule of alerts.rules) {
      const problem = problemFromAlert(rule)
      if (problem && !problems.some((entry) => entry.id === problem.id)) problems.push(problem)
    }
  }
  if (openings) {
    for (const opening of openings.members) {
      if (opening.current_state === 'active') problems.push(problemFromOpening(opening))
    }
  }
  return problems.sort((a, b) => severityRank[a.severity] - severityRank[b.severity])
}

export type ChangeKind = 'sharing' | 'broken' | 'ok' | 'running'

export interface EasyChange {
  id: string
  time: string
  kind: ChangeKind
  sentence: string
  itemId: string | null
}

function changeKind(trace: TraceSummary): ChangeKind {
  if (trace.status === 'failed' || trace.status === 'cancelled' || trace.status === 'interrupted')
    return 'broken'
  if (trace.status === 'running') return 'running'
  if (trace.operation === 'content.group_sharing_apply') return 'sharing'
  return 'ok'
}

/**
 * Recent activity, from the Console's own operation history. There is no Portal
 * change feed, so this is what the Console itself did — never Portal events
 * the Console did not perform. The item link is only shown when the trace
 * summary names an item the Console knows about; otherwise it is null.
 */
export function buildChanges(traces: TraceSummary[], limit = 5): EasyChange[] {
  return traces.slice(0, limit).map((trace) => ({
    id: trace.id,
    time: relativeTime(trace.started_at) || timeOfDay(trace.started_at),
    kind: changeKind(trace),
    sentence: trace.summary || trace.operation,
    itemId: null,
  }))
}

export interface InvestigateStep {
  title: string
  detail: string
  state: 'ok' | 'broken' | 'unknown'
  time: string
}

export interface InvestigateResult {
  steps: InvestigateStep[]
  cause: string
  changedLast: string
}

export function buildInvestigate(
  detail: ItemDetail,
  dependencies: DependencyReport,
  sharing: ItemSharingReport,
  access: AccessReport | null,
): InvestigateResult {
  const item = detail.item
  const nodes = dependencies.nodes.filter((node) => node.key !== dependencies.root_id)
  const unavailable = nodes.filter((node) => node.state !== 'observed')
  const dependencyIncomplete =
    dependencies.truncated || dependencies.warnings.length > 0 || unavailable.length > 0
  const sharingIncomplete =
    sharing.sharing === 'unknown' ||
    sharing.group_evidence === 'unavailable' ||
    sharing.groups_truncated
  const configurationIncomplete =
    detail.data_status === 'unavailable' || detail.data_status === 'unsupported'
  const blocked = access?.steps.find((step) => step.finding === 'sharing_blocks')
  const steps: InvestigateStep[] = [
    {
      title: 'What the item is',
      detail: `${item.title} is a ${item.item_type} owned by ${item.owner}. ${configurationIncomplete ? 'Its configuration could not be fully inspected.' : 'Portal reported its metadata.'}`,
      state: configurationIncomplete ? 'unknown' : 'ok',
      time: relativeTime(detail.checked_at),
    },
    {
      title: 'Reported sharing',
      detail: `${sharingWords(sharing.sharing, sharing.groups)}.${sharingIncomplete ? ' Some sharing evidence is incomplete.' : ''}`,
      state: sharingIncomplete ? 'unknown' : 'ok',
      time: relativeTime(sharing.checked_at),
    },
    {
      title: `Observed dependency references (${nodes.length - unavailable.length} of ${nodes.length})`,
      detail:
        unavailable.length > 0
          ? `Could not verify: ${unavailable.map((node) => node.item?.title ?? shortNodeTitle(node.target)).join(', ')}.`
          : dependencyIncomplete
            ? 'This inspection had limited coverage.'
            : 'Portal reported all references found by this inspection.',
      state: dependencyIncomplete ? 'unknown' : 'ok',
      time: relativeTime(dependencies.checked_at),
    },
    {
      title: 'Account sharing evidence',
      detail:
        blocked?.evidence ??
        (access?.verdict === 'sharing_consistent'
          ? 'Observed sharing prerequisites matched for this account.'
          : 'The available sharing evidence could not establish all prerequisites.'),
      state: blocked ? 'broken' : access?.verdict === 'sharing_consistent' ? 'ok' : 'unknown',
      time: access ? relativeTime(access.checked_at) : '',
    },
  ]
  const cause = blocked
    ? `Sharing needs review for ${blocked.title}. ${blocked.next_step}`
    : steps.some((step) => step.state === 'unknown')
      ? 'The available evidence is incomplete. Verify unobserved dependencies and sharing with the intended account.'
      : 'The inspected metadata and sharing checks found no block. Verify the reported issue in the intended user’s Portal session.'
  return {
    steps,
    cause,
    changedLast: `Sharing was last checked ${relativeTime(sharing.checked_at)}; dependencies were last checked ${relativeTime(dependencies.checked_at)}.`,
  }
}

export interface UserTraceRow {
  key: string
  /** Short display title; the full title is in fullTitle for the tooltip. */
  title: string
  fullTitle: string
  depth: number
  kind: 'item' | 'url'
  itemType: string | null
  status: EasyStatus
  sentence: string
  howDetail: string
  nextStep: string
  isCut: boolean
  to: string | null
}

export interface UserTraceView {
  username: string
  verdict: 'can_reach' | 'blocked' | 'incomplete'
  headline: string
  rows: UserTraceRow[]
  cutTitle: string | null
  /** 'url' when the flow cuts at a service address that did not answer:
      the fix is the service itself, not sharing. Null when there is no cut. */
  cutKind: 'item' | 'url' | null
  fixTo: string
  limitations: string[]
  /** True when the user is a Portal Administrator: the trace is shown
      as reachable regardless of sharing, with no cut and no fix. */
  adminOverride: boolean
  /** Explains the admin result, or — when the verdict is Blocked and
      the administrator status was not established — that the
      sharing-only Blocked does not rule out admin access. */
  adminNote: string | null
}

function traceStatus(access: UserAccessTrace['steps'][number]['access']): EasyStatus {
  if (access === 'allows') return 'ok'
  if (access === 'none') return 'broken'
  return 'unknown'
}

/**
 * Present one user's sharing trace: the item and every dependency in order,
 * the first node with no sharing route highlighted as the cut, and a link to
 * the Sharing screen with this item pre-selected so the fix starts there.
 * Nothing here changes sharing; it only explains where the flow cuts.
 */
/**
 * Collapse the trace's caveat bullets into one short note. The backend
 * repeats the same limit in several wordings ("sharing prerequisites
 * only", "not a live test of effective access", "does not test sign-in,
 * service security, or effective access"); when every limitation says
 * that, one note carries it. A limitation saying something different is
 * not a repeat — it is shown as-is, so no distinct warning is hidden.
 */
export function collapseLimitations(limitations: string[]): string | null {
  if (limitations.length === 0) return null
  const repeatsPrerequisite = (note: string) =>
    /prerequisite|effective access|sign-in|service security/i.test(note)
  if (limitations.every(repeatsPrerequisite))
    return 'Sharing-prerequisite check only — it does not test sign-in, service security, or effective access.'
  // A limitation saying something different is shown as-is, but in the
  // console's own status words: "cannot reach" is the old wording for
  // the status the page now calls "Blocked".
  return limitations[0].replace(/cannot reach/gi, 'Blocked')
}

/**
 * One short recommendation for a blocked trace, naming the item once.
 * The backend's next_step repeats the item name three times ("Add
 * portaladmin to one of the groups X is shared with, or share X with a
 * group portaladmin already belongs to"); the advice is the same either
 * way, so render the short form here and keep the backend text as the
 * tooltip on the recommendation.
 */
export function shortRecommendation(username: string, itemTitle: string): string {
  return `Add ${username} to a group ${itemTitle} is shared with, or share it with a group ${username} already belongs to.`
}

export interface UserTraceOptions {
  /** As in ReachGraphOptions: true for a Portal Administrator, null
      when the administrator status was not established. */
  isAdmin?: boolean | null
  /** Service URL → Portal item id, from buildUrlToItemId(report). */
  urlToItemId?: Map<string, string>
}

export function buildUserTrace(
  trace: UserAccessTrace,
  options: UserTraceOptions = {},
): UserTraceView {
  const isAdmin = options.isAdmin === true
  const rootTitle = trace.steps[0]?.title ?? 'this item'
  // The access the item steps observed, by item id — so a URL step for
  // the same service adopts it instead of staying Not checked.
  const stepByItemId = new Map<string, UserAccessTrace['steps'][number]>()
  for (const step of trace.steps) {
    if (step.kind === 'item' && step.item_id) stepByItemId.set(step.item_id, step)
  }
  const resolveUrlStep = (step: UserAccessTrace['steps'][number]) => {
    if (step.kind !== 'url') return step
    const matchedId =
      options.urlToItemId?.get(normaliseServiceUrl(step.title)) ??
      options.urlToItemId?.get(serviceUrlBase(step.title))
    const matched = matchedId ? stepByItemId.get(matchedId) : undefined
    return matched ? { ...step, access: matched.access, item_id: matchedId } : step
  }
  const effectiveSteps = trace.steps.map(resolveUrlStep)
  const verdict: UserTraceView['verdict'] = isAdmin ? 'can_reach' : trace.verdict
  const headline = isAdmin
    ? `${trace.username} is a Portal Administrator and can reach ${rootTitle} regardless of sharing.`
    : verdict === 'blocked'
      ? `${trace.username} cannot reach ${rootTitle}: the flow cuts at ${trace.cut_title ?? 'a dependency'}.`
      : verdict === 'can_reach'
        ? `${trace.username} can reach ${rootTitle} and every dependency through sharing.`
        : `The Console could not fully check whether ${trace.username} can reach ${rootTitle}.`
  const adminNote = isAdmin
    ? `${trace.username} is a Portal Administrator, so sharing is not the deciding factor for their access. The sharing route below is shown for reference only.`
    : options.isAdmin === null && trace.verdict === 'blocked'
      ? `Portal Administrator status for ${trace.username} was not established, so this sharing-only Blocked does not rule out admin access.`
      : null
  return {
    username: trace.username,
    verdict,
    headline,
    rows: effectiveSteps.map((step) => ({
      key: step.node_key,
      // A raw service URL in this column wrapped mid-word ("World_I /
      // magery/MapServer"); show the same short name the graph uses
      // and keep the full URL as the tooltip.
      title: shortNodeTitle(step.title),
      fullTitle: step.title,
      depth: step.depth,
      kind: step.kind,
      // Only item steps have a type; a URL step is an address, not an item.
      // A URL step resolved to a Portal item takes that item's type.
      itemType:
        step.kind === 'item'
          ? step.item_type
          : step.item_id
            ? (stepByItemId.get(step.item_id)?.item_type ?? null)
            : null,
      status: isAdmin ? 'ok' : traceStatus(step.access),
      sentence: isAdmin
        ? `${trace.username} can reach ${step.title} as a Portal Administrator, regardless of sharing.`
        : step.sentence,
      howDetail: isAdmin
        ? 'Portal Administrator — access does not depend on sharing'
        : step.how_detail,
      nextStep: step.next_step,
      isCut: isAdmin ? false : step.is_cut,
      to:
        step.kind === 'item' && step.item_id
          ? `/items/${step.item_id}`
          : step.item_id
            ? `/items/${step.item_id}`
            : null,
    })),
    cutTitle: isAdmin ? null : trace.cut_title,
    cutKind: isAdmin ? null : (trace.steps.find((step) => step.is_cut)?.kind ?? null),
    fixTo: `/sharing?item=${trace.item_id}`,
    limitations: trace.limitations,
    adminOverride: isAdmin,
    adminNote,
  }
}
