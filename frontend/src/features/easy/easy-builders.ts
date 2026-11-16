import type { AlertsStatus } from '../../api/alerts.ts'
import type { AccessReport, DependencyReport, ItemDetail } from '../../api/content-types.ts'
import type { ItemSharingReport } from '../../api/item-sharing.ts'
import type { IncidentOpenings } from '../../api/incident-contract.ts'
import type { TraceSummary } from '../../api/operations-types.ts'
import type { HealthOverview, HealthStatus } from '../../api/types.ts'
import type { UserAccessTrace } from '../../api/user-trace.ts'

export type EasyStatus = 'ok' | 'check' | 'broken' | 'unknown'

export function healthToEasy(status: HealthStatus): EasyStatus {
  if (status === 'healthy') return 'ok'
  if (status === 'down') return 'broken'
  if (status === 'degraded') return 'check'
  return 'unknown'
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

export type ChangeKind = 'shared' | 'broken' | 'ok' | 'updated'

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
  if (trace.operation.includes('sharing')) return 'shared'
  if (trace.operation.includes('update') || trace.operation.includes('change')) return 'updated'
  return 'ok'
}

/**
 * Latest changes, from the Console's own operation history. There is no Portal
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
  state: 'ok' | 'broken'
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
  const broken = nodes.filter((node) => node.state !== 'observed')
  const healthyCount = nodes.length - broken.length
  const steps: InvestigateStep[] = [
    {
      title: 'What the item is',
      detail: `${item.title} is a ${item.item_type} owned by ${item.owner}. It exists in Portal and its definition is ${detail.data_status === 'parsed' ? 'valid' : detail.data_status}.`,
      state: 'ok',
      time: 'Checked just now',
    },
    {
      title: 'Who can see it',
      detail: `${sharingWords(sharing.sharing, sharing.groups)}. Last sharing check was ${relativeTime(sharing.checked_at)}.`,
      state: 'ok',
      time: 'Checked just now',
    },
    {
      title: `Healthy dependencies (${healthyCount} of ${nodes.length})`,
      detail:
        nodes.length === 0
          ? 'This item has no recorded dependencies.'
          : nodes
              .filter((node) => node.state === 'observed')
              .map((node) => node.item?.title ?? node.target)
              .join(', ') || 'No dependency is responding normally.',
      state: 'ok',
      time: 'Checked just now',
    },
  ]
  if (broken.length > 0) {
    const first = broken[0]
    steps.push({
      title: 'Broken dependency found',
      detail: `${first.item?.title ?? first.target} stopped responding (${first.message || first.state}).`,
      state: 'broken',
      time: `Failed ${relativeTime(dependencies.checked_at)}`,
    })
  } else {
    steps.push({
      title: 'No broken dependency found',
      detail: 'Every recorded dependency responded normally on the last check.',
      state: 'ok',
      time: 'Checked just now',
    })
  }
  const blocked = access?.steps.find((step) => step.finding === 'sharing_blocks')
  const cause =
    broken.length > 0
      ? `Most likely cause: The item itself is OK, but its ${broken.length === 1 ? 'dependency' : 'dependencies'} ${broken.map((node) => `'${node.item?.title ?? node.target}'`).join(', ')} stopped responding.`
      : blocked
        ? `Most likely cause: Sharing blocks access here — ${blocked.evidence}`
        : 'Most likely cause: No broken dependency or sharing block was found. The problem may be outside what the Console can see — check the Portal log for this item.'
  return {
    steps,
    cause,
    changedLast: `Sharing was last checked ${relativeTime(sharing.checked_at)}; dependencies were last checked ${relativeTime(dependencies.checked_at)}.`,
  }
}

export interface UserTraceRow {
  key: string
  title: string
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
  fixTo: string
  limitations: string[]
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
export function buildUserTrace(trace: UserAccessTrace): UserTraceView {
  const rootTitle = trace.steps[0]?.title ?? 'this item'
  const headline =
    trace.verdict === 'blocked'
      ? `${trace.username} cannot reach ${rootTitle}: the flow cuts at ${trace.cut_title ?? 'a dependency'}.`
      : trace.verdict === 'can_reach'
        ? `${trace.username} can reach ${rootTitle} and every dependency through sharing.`
        : `The Console could not fully check whether ${trace.username} can reach ${rootTitle}.`
  return {
    username: trace.username,
    verdict: trace.verdict,
    headline,
    rows: trace.steps.map((step) => ({
      key: step.node_key,
      title: step.title,
      depth: step.depth,
      kind: step.kind,
      // Only item steps have a type; a URL step is an address, not an item.
      itemType: step.kind === 'item' ? step.item_type : null,
      status: traceStatus(step.access),
      sentence: step.sentence,
      howDetail: step.how_detail,
      nextStep: step.next_step,
      isCut: step.is_cut,
      to: step.kind === 'item' && step.item_id ? `/items/${step.item_id}` : null,
    })),
    cutTitle: trace.cut_title,
    fixTo: `/sharing?item=${trace.item_id}`,
    limitations: trace.limitations,
  }
}
