import { readRecordedAlert } from './alert-records.ts'
import {
  object,
  id,
  integer,
  time,
  refused,
  PREVIEW_LIFETIME_US,
  ONE_MINUTE_US,
  ONE_DAY_US,
  SEVEN_DAYS_US,
} from './alert-contract-values.ts'
import {
  parseMaintenancePreview,
  parseMaintenanceResult,
  maintenanceResultMatches,
} from './alert-maintenance-contract.ts'
import type { MaintenancePreview, MaintenanceResult } from './alert-maintenance-contract.ts'
import { jobMaintenancePreview, jobMaintenanceResult, instant } from './job-notice-contract.ts'
import type { JobMaintenancePreview, JobMaintenanceResult } from './job-notice-contract.ts'

export type MaintenanceRequestFamily = 'maintenance' | 'job_maintenance'
interface RecordedBase {
  id: string
  requested_at: string
  limited: boolean
}
export type MaintenanceRequestRecord =
  | (RecordedBase & {
      family: 'maintenance'
      proposal: MaintenancePreview
      outcome: MaintenanceResult | null
    })
  | (RecordedBase & {
      family: 'job_maintenance'
      proposal: JobMaintenancePreview
      outcome: JobMaintenanceResult | null
    })
export interface MaintenanceRequestPage {
  family: MaintenanceRequestFamily
  records: MaintenanceRequestRecord[]
  start: number
  next_start: number
  limited: boolean
  checked_at: string
}
export const MAINTENANCE_REQUEST_MAX = 1500
const routes = {
  maintenance: '/api/alerts/maintenance/requests',
  job_maintenance: '/api/alerts/job-notices/maintenance/requests',
}
function route(family: MaintenanceRequestFamily) {
  if (family !== 'maintenance' && family !== 'job_maintenance') throw refused()
  return routes[family]
}
export function maintenanceRequest(
  value: unknown,
  family: MaintenanceRequestFamily,
): MaintenanceRequestRecord {
  route(family)
  const row = object(value)
  if (row.family !== family || typeof row.limited !== 'boolean') throw refused()
  const proposal =
    family === 'maintenance'
      ? parseMaintenancePreview(row.proposal)
      : jobMaintenancePreview(row.proposal)
  const outcome =
    row.outcome === null
      ? null
      : family === 'maintenance'
        ? parseMaintenanceResult(row.outcome)
        : jobMaintenanceResult(row.outcome)
  const identifier = id(row.id),
    requested = time(row.requested_at)
  const created = instant(proposal.created_at),
    expires = instant(proposal.expires_at)
  const duration = instant(proposal.window.ends_at) - instant(proposal.window.starts_at)
  if (
    identifier !== proposal.id ||
    proposal.state !== 'preview' ||
    proposal.result !== null ||
    expires - created !== PREVIEW_LIFETIME_US ||
    instant(requested) < created ||
    instant(requested) >= expires ||
    duration < ONE_MINUTE_US ||
    duration > ONE_DAY_US ||
    instant(proposal.window.ends_at) <= created ||
    (proposal.action === 'schedule' &&
      (instant(proposal.window.starts_at) < created ||
        instant(proposal.window.starts_at) > created + SEVEN_DAYS_US)) ||
    (outcome !== null &&
      (row.limited ||
        !maintenanceResultMatches<string>(outcome, proposal) ||
        instant(outcome.changed_at) < instant(requested) ||
        instant(outcome.changed_at) >= expires ||
        instant(outcome.changed_at) >= instant(outcome.window.ends_at)))
  )
    throw refused()
  return {
    id: identifier,
    family,
    requested_at: requested,
    proposal,
    outcome,
    limited: row.limited,
  } as MaintenanceRequestRecord
}
export function maintenanceRequestPage(
  value: unknown,
  family: MaintenanceRequestFamily,
  start: number,
): MaintenanceRequestPage {
  const row = object(value),
    actual = integer(row.start, 0, MAINTENANCE_REQUEST_MAX)
  const next = row.next_start === -1 ? -1 : integer(row.next_start, 0, MAINTENANCE_REQUEST_MAX)
  if (
    row.family !== family ||
    actual !== start ||
    actual % 20 ||
    (next !== -1 && next !== start + 20) ||
    typeof row.limited !== 'boolean' ||
    !Array.isArray(row.records) ||
    row.records.length > 20
  )
    throw refused()
  const records = row.records.map((record) => maintenanceRequest(record, family)),
    checked = time(row.checked_at)
  if (
    new Set(records.map((record) => record.id)).size !== records.length ||
    (next !== -1 && records.length < 20 && !row.limited) ||
    records.some(
      (record) =>
        (record.limited && !row.limited) ||
        instant(record.requested_at) > instant(checked) ||
        (record.outcome !== null && instant(record.outcome.changed_at) > instant(checked)),
    ) ||
    records.some(
      (record, index) =>
        index > 0 &&
        (instant(record.requested_at) > instant(records[index - 1].requested_at) ||
          (instant(record.requested_at) === instant(records[index - 1].requested_at) &&
            record.id >= records[index - 1].id)),
    )
  )
    throw refused()
  return {
    family,
    records,
    start: actual,
    next_start: next,
    limited: row.limited,
    checked_at: checked,
  }
}
const unavailable =
  'The maintenance request is unavailable. Keep its outcome unknown; no change was resent.'
export const maintenanceRequestsApi = {
  page: async (
    context: string,
    family: MaintenanceRequestFamily,
    start: number,
    signal: AbortSignal,
  ) => {
    const path = route(family)
    integer(start, 0, MAINTENANCE_REQUEST_MAX)
    if (start % 20) throw refused()
    return maintenanceRequestPage(
      await readRecordedAlert(context, path + '?start=' + start, signal, unavailable),
      family,
      start,
    )
  },
  record: async (
    context: string,
    family: MaintenanceRequestFamily,
    identifier: string,
    signal: AbortSignal,
  ) => {
    const path = route(family)
    id(identifier)
    const record = maintenanceRequest(
      await readRecordedAlert(context, path + '/' + identifier, signal, unavailable),
      family,
    )
    if (record.id !== identifier) throw refused()
    return record
  },
}
