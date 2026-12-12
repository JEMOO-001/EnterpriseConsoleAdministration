import { readPortal } from './session-read.ts'
import { validIdentifier, validUsername } from './group-sharing.ts'

export type DependencyPlanReason =
  | 'already_shared'
  | 'broad_sharing'
  | 'not_owned'
  | 'unsupported_type'
  | 'shared_with_other_groups'
  | 'not_granted'
  | 'fenced'
  | 'evidence_unavailable'
  | 'external_reference'

export interface DependencySharingPlanRow {
  key: string
  item_id: string | null
  title: string | null
  item_type: string | null
  kind: 'item' | 'url'
  depth: number
  group_sharing: 'shared' | 'not_shared' | 'unknown'
  plan: 'share' | 'none' | 'blocked'
  plan_reason: DependencyPlanReason | null
  note: string
}

export interface DependencySharingPlan {
  item_id: string
  group_id: string
  username: string
  root: DependencySharingPlanRow
  dependencies: DependencySharingPlanRow[]
  dependencies_truncated: boolean
  checked_at: string
  scope: string
  sharing_applied: false
  effective_access_tested: false
  limitations: string[]
}

const idPattern = /^[a-f0-9]{32}$/
const urlKeyPattern = /^url:[a-f0-9]{20}$/
const planReasons: DependencyPlanReason[] = [
  'already_shared',
  'broad_sharing',
  'not_owned',
  'unsupported_type',
  'shared_with_other_groups',
  'not_granted',
  'fenced',
  'evidence_unavailable',
  'external_reference',
]
const refuse = (): never => {
  throw new Error('The dependency sharing plan could not be verified.')
}
function record(value: unknown): Record<string, unknown> {
  return value && typeof value === 'object' && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : refuse()
}
function text(value: unknown, limit: number): string {
  return typeof value === 'string' && value.trim().length > 0 && value.length <= limit
    ? value
    : refuse()
}
function optionalText(value: unknown, limit: number): string | null {
  if (value === null) return null
  return text(value, limit)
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
function identifier(value: unknown): string {
  const id = text(value, 32)
  if (!idPattern.test(id)) return refuse()
  return id
}
function key(value: unknown): string {
  const entry = text(value, 64)
  if (!idPattern.test(entry) && !urlKeyPattern.test(entry)) return refuse()
  return entry
}
function row(value: unknown): DependencySharingPlanRow {
  const data = record(value)
  const rowKey = key(data.key)
  const kind = data.kind
  if (kind !== 'item' && kind !== 'url') return refuse()
  if (kind === 'item' && !idPattern.test(rowKey)) return refuse()
  if (kind === 'url' && !urlKeyPattern.test(rowKey)) return refuse()
  const itemId = data.item_id
  if (kind === 'item' && (typeof itemId !== 'string' || !idPattern.test(itemId))) return refuse()
  if (kind === 'url' && itemId !== null) return refuse()
  if (
    typeof data.depth !== 'number' ||
    !Number.isInteger(data.depth) ||
    data.depth < 0 ||
    data.depth > 3 ||
    !['shared', 'not_shared', 'unknown'].includes(data.group_sharing as string) ||
    !['share', 'none', 'blocked'].includes(data.plan as string) ||
    (data.plan_reason !== null &&
      (typeof data.plan_reason !== 'string' ||
        !planReasons.includes(data.plan_reason as DependencyPlanReason)))
  )
    return refuse()
  const plan = data.plan as DependencySharingPlanRow['plan']
  const reason = data.plan_reason as DependencyPlanReason | null
  if (plan === 'share' && reason !== null) return refuse()
  if (plan === 'blocked' && reason === null) return refuse()
  if (plan === 'none' && reason !== 'already_shared' && reason !== 'broad_sharing') return refuse()
  // `shared_with_other_groups` is no longer a live reason: the backend never
  // emits it — a row shared with other groups but not the target falls through
  // to the ownership, type and grant checks and is marked `share` with no
  // reason when they pass. A row carrying it cannot be verified under additive
  // sharing (it would claim a shareable row is blocked, or a no-change row
  // needs a change), so refuse the whole plan rather than showing it.
  if (reason === 'shared_with_other_groups') return refuse()
  return {
    key: rowKey,
    item_id: itemId as string | null,
    title: optionalText(data.title, 1024),
    item_type: optionalText(data.item_type, 256),
    kind,
    depth: data.depth,
    group_sharing: data.group_sharing as DependencySharingPlanRow['group_sharing'],
    plan,
    plan_reason: reason,
    note: text(data.note, 1024),
  }
}

export function dependencySharingPlan(
  value: unknown,
  expectedItemId?: string,
  expectedGroupId?: string,
): DependencySharingPlan {
  const data = record(value)
  const expectedItem = expectedItemId ? expectedItemId.toLowerCase() : undefined
  const expectedGroup = expectedGroupId ? expectedGroupId.toLowerCase() : undefined
  if (
    (expectedItem && !idPattern.test(expectedItem)) ||
    (expectedGroup && !idPattern.test(expectedGroup)) ||
    (expectedItem && data.item_id !== expectedItem) ||
    (expectedGroup && data.group_id !== expectedGroup) ||
    typeof data.username !== 'string' ||
    data.username.trim().length < 1 ||
    data.username.length > 128 ||
    !Array.isArray(data.dependencies) ||
    data.dependencies.length > 24 ||
    typeof data.dependencies_truncated !== 'boolean' ||
    data.sharing_applied !== false ||
    data.effective_access_tested !== false ||
    !Array.isArray(data.limitations) ||
    data.limitations.length < 1 ||
    data.limitations.length > 8
  )
    return refuse()
  return {
    item_id: identifier(data.item_id),
    group_id: identifier(data.group_id),
    username: text(data.username, 128),
    root: row(data.root),
    dependencies: data.dependencies.map(row),
    dependencies_truncated: data.dependencies_truncated,
    checked_at: checkedAt(data.checked_at),
    scope: text(data.scope, 256),
    sharing_applied: false,
    effective_access_tested: false,
    limitations: data.limitations.map((entry) => text(entry, 1024)),
  }
}

export const dependencySharingApi = {
  async plan(
    itemId: string,
    groupId: string,
    username: string,
    signal: AbortSignal,
  ): Promise<DependencySharingPlan> {
    if (!validIdentifier(itemId) || !validIdentifier(groupId) || !validUsername(username))
      return refuse()
    const params = new URLSearchParams({
      item_id: itemId.toLowerCase(),
      group_id: groupId.toLowerCase(),
      username: username.trim(),
    })
    const data = await readPortal<unknown>(
      `/api/group-sharing/dependencies?${params.toString()}`,
      signal,
    )
    return dependencySharingPlan(data, itemId, groupId)
  },
}
