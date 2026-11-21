import { readPortal } from './session-read.ts'

export type UserTraceAccess = 'allows' | 'none' | 'unknown'
export type UserTraceHow = 'direct' | 'group' | 'org' | 'everyone' | 'none' | 'unknown'

export interface UserTraceStep {
  node_key: string
  item_id: string | null
  title: string
  depth: number
  path: string[]
  kind: 'item' | 'url'
  access: UserTraceAccess
  how: UserTraceHow
  how_detail: string
  sentence: string
  next_step: string
  matched_groups: { id: string; title: string }[]
  observed_sharing: 'public' | 'org' | 'shared' | 'private' | 'unknown' | null
  item_type: string | null
  is_cut: boolean
}

export interface UserTraceSubject {
  username: string
  status: 'observed' | 'unavailable' | 'not_checked'
  disabled: boolean | null
  org_id: string | null
  group_count: number | null
  groups_truncated: boolean
  checked_at: string | null
  notes: string[]
}

export interface UserAccessTrace {
  item_id: string
  username: string
  verdict: 'can_reach' | 'blocked' | 'incomplete'
  cut_node_key: string | null
  cut_title: string | null
  steps: UserTraceStep[]
  subject: UserTraceSubject | null
  limitations: string[]
  effective_access_tested: false
  checked_at: string
  scope: string
}

const refuse = (): never => {
  throw new Error('The sharing trace for this user could not be verified.')
}
function record(value: unknown): Record<string, unknown> {
  return value && typeof value === 'object' && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : refuse()
}
function text(value: unknown, limit: number): string {
  return typeof value === 'string' && value.length > 0 && value.length <= limit ? value : refuse()
}
function optionalText(value: unknown, limit: number): string | null {
  return value === null ? null : text(value, limit)
}
function checkedAt(value: unknown): string {
  const stamp = text(value, 40)
  if (!/^(?!0000)\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|\+00:00)$/.test(stamp))
    return refuse()
  const date = new Date(stamp)
  if (!Number.isFinite(date.getTime()) || date.toISOString().slice(0, 19) !== stamp.slice(0, 19))
    return refuse()
  return stamp
}
function optionalCheckedAt(value: unknown): string | null {
  return value === null ? null : checkedAt(value)
}
function isRecord(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === 'object' && !Array.isArray(value)
}
function stringList(value: unknown): string[] {
  if (!Array.isArray(value) || value.some((entry) => typeof entry !== 'string')) return refuse()
  return value as string[]
}
function enumValue<T extends string>(value: unknown, allowed: readonly T[]): T {
  return typeof value === 'string' && (allowed as readonly string[]).includes(value)
    ? (value as T)
    : refuse()
}
function matchedGroups(value: unknown): { id: string; title: string }[] {
  if (!Array.isArray(value)) return refuse()
  return value.map((entry) => {
    const group = record(entry)
    const id = text(group.id, 32)
    if (!/^[a-f0-9]{32}$/.test(id)) return refuse()
    return { id, title: text(group.title, 1024) }
  })
}

function userTraceStep(value: unknown): UserTraceStep {
  const step = record(value)
  const itemId = optionalText(step.item_id, 32)
  if (itemId !== null && !/^[a-f0-9]{32}$/.test(itemId)) return refuse()
  const path = stringList(step.path)
  const depth = step.depth
  if (
    typeof depth !== 'number' ||
    !Number.isInteger(depth) ||
    depth < 0 ||
    depth !== path.length - 1
  )
    return refuse()
  const access = enumValue(step.access, ['allows', 'none', 'unknown'] as const)
  const how = enumValue(step.how, [
    'direct',
    'group',
    'org',
    'everyone',
    'none',
    'unknown',
  ] as const)
  const kind = enumValue(step.kind, ['item', 'url'] as const)
  // The backend's contract for item steps: a blocked step has no route, an
  // allowed step names one, and an unknown step stays unknown. A service
  // address step has no sharing route at all — the probe is its evidence —
  // so a probed URL step carries how "unknown" with access "allows" (it
  // answered when checked) or "none" (it did not answer when checked).
  // Anything else is not a trace.
  if (kind === 'url') {
    if (access === 'allows' && how !== 'unknown') return refuse()
    if (access === 'none' && how !== 'unknown') return refuse()
    if (access === 'unknown' && how !== 'unknown') return refuse()
  } else {
    if (access === 'none' && how !== 'none') return refuse()
    if (
      access === 'allows' &&
      how !== 'direct' &&
      how !== 'group' &&
      how !== 'org' &&
      how !== 'everyone'
    )
      return refuse()
    if (access === 'unknown' && how !== 'unknown') return refuse()
  }
  return {
    node_key: text(step.node_key, 64),
    item_id: itemId,
    title: text(step.title, 1024),
    depth,
    path,
    kind,
    access,
    how,
    how_detail: text(step.how_detail, 1024),
    sentence: text(step.sentence, 2048),
    next_step: text(step.next_step, 2048),
    matched_groups: matchedGroups(step.matched_groups),
    observed_sharing:
      step.observed_sharing === null
        ? null
        : enumValue(step.observed_sharing, [
            'public',
            'org',
            'shared',
            'private',
            'unknown',
          ] as const),
    item_type: optionalText(step.item_type, 200),
    is_cut: typeof step.is_cut === 'boolean' ? step.is_cut : refuse(),
  }
}

function userTraceSubject(value: unknown): UserTraceSubject | null {
  if (value === null) return null
  const subject = record(value)
  return {
    username: text(subject.username, 128),
    status: enumValue(subject.status, ['observed', 'unavailable', 'not_checked'] as const),
    disabled:
      typeof subject.disabled === 'boolean' || subject.disabled === null
        ? subject.disabled
        : refuse(),
    org_id: optionalText(subject.org_id, 128),
    group_count:
      typeof subject.group_count === 'number' && Number.isInteger(subject.group_count)
        ? subject.group_count
        : subject.group_count === null
          ? null
          : refuse(),
    groups_truncated:
      typeof subject.groups_truncated === 'boolean' ? subject.groups_truncated : refuse(),
    checked_at: optionalCheckedAt(subject.checked_at),
    notes: stringList(subject.notes),
  }
}

/** Strictly validate one user-trace response; anything unexpected is refused, never rendered. */
export function userAccessTraceView(value: unknown): UserAccessTrace {
  const trace = record(value)
  const itemId = text(trace.item_id, 32)
  if (!/^[a-f0-9]{32}$/.test(itemId)) return refuse()
  if (!Array.isArray(trace.steps) || trace.steps.length < 1) return refuse()
  const steps = trace.steps.map((step) => userTraceStep(step))
  const cutKeys = steps.filter((step) => step.is_cut)
  if (cutKeys.length > 1) return refuse()
  if (trace.verdict === 'blocked' && cutKeys.length !== 1) return refuse()
  if (trace.verdict !== 'blocked' && cutKeys.length !== 0) return refuse()
  const cut = cutKeys[0] ?? null
  if (cut && cut.access !== 'none') return refuse()
  if (trace.cut_node_key !== (cut?.node_key ?? null)) return refuse()
  if (trace.cut_title !== (cut?.title ?? null)) return refuse()
  if (!isRecord(trace.subject) && trace.subject !== null) return refuse()
  return {
    item_id: itemId,
    username: text(trace.username, 128),
    verdict: enumValue(trace.verdict, ['can_reach', 'blocked', 'incomplete'] as const),
    cut_node_key: cut?.node_key ?? null,
    cut_title: cut?.title ?? null,
    steps,
    subject: userTraceSubject(trace.subject),
    limitations: stringList(trace.limitations),
    effective_access_tested: trace.effective_access_tested === false ? false : refuse(),
    checked_at: checkedAt(trace.checked_at),
    scope: text(trace.scope, 200),
  }
}

export const userTraceApi = {
  read: async (id: string, username: string, signal: AbortSignal): Promise<UserAccessTrace> => {
    const trace = await readPortal<unknown>(
      `/api/access/${id}/user-trace?username=${encodeURIComponent(username)}`,
      signal,
    )
    return userAccessTraceView(trace)
  },
}
