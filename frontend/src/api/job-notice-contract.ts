import {
  object,
  id,
  integer,
  time,
  refused,
  instant,
  PREVIEW_LIFETIME_US,
  ONE_MINUTE_US,
  ONE_DAY_US,
} from './alert-contract-values.ts'
export { instant } from './alert-contract-values.ts'
import { parseJobFailure } from './job-failures.ts'
import type { JobFailure } from './job-failures.ts'
import {
  parseMaintenanceState,
  parseMaintenancePreview,
  parseMaintenanceResult,
  maintenanceResultMatches,
  checkedMaintenanceReceipt,
} from './alert-maintenance-contract.ts'
import type {
  MaintenanceState,
  MaintenancePreview,
  MaintenanceResult,
} from './alert-maintenance-contract.ts'

export const jobPolicies = {
  portal_health: 'job_health',
  enterprise_inventory: 'job_inventory',
  monitoring_collection: 'job_monitoring',
  metric_collection: 'job_metrics',
} as const
export type JobPolicy = (typeof jobPolicies)[keyof typeof jobPolicies]
export type JobMaintenancePreview = MaintenancePreview<JobPolicy>
export type JobMaintenanceResult = MaintenanceResult<JobPolicy>
export interface JobNoticeResult {
  id: string
  job: JobFailure
  evaluated_at: string
  maintenance_revision: number
  maintenance_window_id: string | null
  suppressed: boolean
  inbox: boolean
}
export interface JobNoticePreview {
  id: string
  job: JobFailure
  maintenance_revision: number
  maintenance_window_id: string | null
  suppressed: boolean
  created_at: string
  expires_at: string
  state: 'preview' | 'applied' | 'expired'
  result: JobNoticeResult | null
}
export interface JobPolicyState {
  kind: JobFailure['kind']
  probe: JobPolicy
  revision: number
  notice_count: number
  recent_notice_count?: number
  archived_notice_count?: number
  last_evaluation: JobNoticeResult | null
  maintenance: MaintenanceState
  checked_at: string
}
export interface JobNoticeHistory {
  records: JobNoticePreview[]
  start: number
  next_start: number
  limited: boolean
  checked_at: string
}
function bool(value: unknown): boolean {
  if (typeof value !== 'boolean') throw refused()
  return value
}
function scope(value: unknown): JobPolicy {
  if (typeof value !== 'string' || !Object.values(jobPolicies).includes(value as JobPolicy))
    throw refused()
  return value as JobPolicy
}
export function jobNoticeResult(value: unknown): JobNoticeResult {
  const row = object(value),
    evaluated = time(row.evaluated_at),
    suppressed = bool(row.suppressed)
  const window = row.maintenance_window_id === null ? null : id(row.maintenance_window_id)
  const inbox = bool(row.inbox)
  if (suppressed !== (window !== null) || inbox === suppressed) throw refused()
  return {
    id: id(row.id),
    job: parseJobFailure(row.job, evaluated),
    evaluated_at: evaluated,
    maintenance_revision: integer(row.maintenance_revision, 0, 200),
    maintenance_window_id: window,
    suppressed,
    inbox,
  }
}
export function noticeMatches(result: JobNoticeResult, preview: JobNoticePreview): boolean {
  return (
    result.id === preview.id &&
    JSON.stringify(result.job) === JSON.stringify(preview.job) &&
    result.maintenance_revision === preview.maintenance_revision &&
    result.maintenance_window_id === preview.maintenance_window_id &&
    result.suppressed === preview.suppressed &&
    instant(result.evaluated_at) >= instant(preview.created_at) &&
    instant(result.evaluated_at) < instant(preview.expires_at)
  )
}
export function jobNoticePreview(value: unknown): JobNoticePreview {
  const row = object(value),
    created = time(row.created_at),
    expires = time(row.expires_at)
  if (typeof row.state !== 'string' || !['preview', 'applied', 'expired'].includes(row.state))
    throw refused()
  const suppressed = bool(row.suppressed),
    window = row.maintenance_window_id === null ? null : id(row.maintenance_window_id)
  if (
    instant(expires) - instant(created) !== PREVIEW_LIFETIME_US ||
    suppressed !== (window !== null)
  )
    throw refused()
  const preview: JobNoticePreview = {
    id: id(row.id),
    job: parseJobFailure(row.job, created),
    created_at: created,
    expires_at: expires,
    state: row.state as JobNoticePreview['state'],
    suppressed,
    maintenance_window_id: window,
    maintenance_revision: integer(row.maintenance_revision, 0, 200),
    result: row.result === null ? null : jobNoticeResult(row.result),
  }
  if (
    preview.state === 'applied'
      ? !preview.result || !noticeMatches(preview.result, preview)
      : preview.result !== null
  )
    throw refused()
  return preview
}
export function checkedNotice(
  receipt: JobNoticePreview,
  original: JobNoticePreview,
): JobNoticePreview {
  if (
    receipt.id !== original.id ||
    receipt.created_at !== original.created_at ||
    receipt.expires_at !== original.expires_at ||
    JSON.stringify(receipt.job) !== JSON.stringify(original.job) ||
    receipt.maintenance_revision !== original.maintenance_revision ||
    receipt.maintenance_window_id !== original.maintenance_window_id ||
    receipt.suppressed !== original.suppressed ||
    (original.state === 'applied' &&
      (receipt.state !== 'applied' ||
        JSON.stringify(receipt.result) !== JSON.stringify(original.result)))
  )
    throw refused()
  return receipt
}
export function jobPolicy(value: unknown, kind: JobFailure['kind']): JobPolicyState {
  const row = object(value),
    checked = time(row.checked_at)
  if (row.kind !== kind || row.probe !== jobPolicies[kind]) throw refused()
  const revision = integer(row.revision, 0, 1100),
    count = integer(row.notice_count, 0, 1100),
    last = row.last_evaluation === null ? null : jobNoticeResult(row.last_evaluation)
  const archived =
    row.archived_notice_count === undefined ? 0 : integer(row.archived_notice_count, 0, 1000)
  const recent =
    row.recent_notice_count === undefined
      ? count - archived
      : integer(row.recent_notice_count, 0, 100)
  if (
    recent < 0 ||
    recent > 100 ||
    recent + archived !== count ||
    revision > count ||
    (revision === 0) !== (last === null) ||
    (last && (last.job.kind !== kind || instant(last.evaluated_at) > instant(checked)))
  )
    throw refused()
  return {
    kind,
    probe: scope(row.probe),
    revision,
    notice_count: count,
    ...(row.recent_notice_count !== undefined || row.archived_notice_count !== undefined
      ? { recent_notice_count: recent, archived_notice_count: archived }
      : {}),
    last_evaluation: last,
    maintenance: parseMaintenanceState(row.maintenance),
    checked_at: checked,
  }
}
export function jobMaintenanceResult(value: unknown): JobMaintenanceResult {
  const result = parseMaintenanceResult(value, scope)
  integer(result.revision, 0, 1100)
  const duration = instant(result.window.ends_at) - instant(result.window.starts_at)
  if (
    duration < ONE_MINUTE_US ||
    duration > ONE_DAY_US ||
    instant(result.changed_at) >= instant(result.window.ends_at)
  )
    throw refused()
  return result
}
export function jobMaintenancePreview(value: unknown): JobMaintenancePreview {
  const preview = parseMaintenancePreview(value, scope)
  integer(preview.revision, 0, 1100)
  const duration = instant(preview.window.ends_at) - instant(preview.window.starts_at)
  if (
    duration < ONE_MINUTE_US ||
    duration > ONE_DAY_US ||
    instant(preview.expires_at) - instant(preview.created_at) !== PREVIEW_LIFETIME_US
  )
    throw refused()
  if (preview.result) {
    jobMaintenanceResult(preview.result)
    if (!maintenanceMatches(preview.result, preview)) throw refused()
  }
  return preview
}
export function maintenanceMatches(
  result: JobMaintenanceResult,
  preview: JobMaintenancePreview,
): boolean {
  return (
    maintenanceResultMatches(result, preview) &&
    instant(result.changed_at) >= instant(preview.created_at) &&
    instant(result.changed_at) < instant(preview.expires_at)
  )
}
export function checkedJobMaintenance(
  receipt: JobMaintenancePreview,
  original: JobMaintenancePreview,
): JobMaintenancePreview {
  checkedMaintenanceReceipt(receipt, original)
  if (
    (receipt.result && !maintenanceMatches(receipt.result, original)) ||
    (original.state === 'applied' &&
      JSON.stringify(receipt.result) !== JSON.stringify(original.result))
  )
    throw refused()
  return receipt
}
export function jobNoticeHistory(value: unknown, start: number): JobNoticeHistory {
  const row = object(value),
    actual = integer(row.start, 0, 1080),
    next = row.next_start === -1 ? -1 : integer(row.next_start, 0, 1080),
    checked = time(row.checked_at)
  if (
    actual !== start ||
    actual % 20 ||
    (next !== -1 && next !== start + 20) ||
    !Array.isArray(row.records) ||
    row.records.length > 20 ||
    typeof row.limited !== 'boolean'
  )
    throw refused()
  const records = row.records.map(jobNoticePreview)
  if (
    records.some(
      (p) =>
        p.state !== 'applied' || !p.result || instant(p.result.evaluated_at) > instant(checked),
    ) ||
    new Set(records.map((p) => p.id)).size !== records.length ||
    new Set(records.map((p) => p.job.id)).size !== records.length ||
    (next !== -1 && !row.limited && records.length !== 20)
  )
    throw refused()
  return { records, start: actual, next_start: next, limited: row.limited, checked_at: checked }
}
