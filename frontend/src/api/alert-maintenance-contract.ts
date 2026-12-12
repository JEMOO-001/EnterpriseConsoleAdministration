import type { Probe } from './alerts.ts'
import { MAX_ALERT_REVISION } from './alert-archive-contract.ts'
import {
  object,
  id,
  integer,
  probe,
  time,
  refused,
  instant,
  PREVIEW_LIFETIME_US,
  ONE_MINUTE_US,
  ONE_DAY_US,
  SEVEN_DAYS_US,
} from './alert-contract-values.ts'

export type MaintenanceReason = 'planned_work' | 'upgrade' | 'investigation'
export interface MaintenanceWindow {
  id: string
  starts_at: string
  ends_at: string
  reason: MaintenanceReason
  cancelled_at: string | null
}
export interface MaintenanceState {
  revision: number
  scheduled_windows: number
  changed_at: string | null
  window: MaintenanceWindow | null
}
export type MaintenanceChoice =
  | { action: 'schedule'; starts_at: string; ends_at: string; reason: MaintenanceReason }
  | { action: 'cancel'; window_id: string }
export interface MaintenanceResult<P extends string = Probe> {
  id: string
  probe: P
  revision: number
  maintenance_revision: number
  action: 'schedule' | 'cancel'
  changed_at: string
  window: MaintenanceWindow
}
export interface MaintenancePreview<P extends string = Probe> {
  id: string
  probe: P
  revision: number
  maintenance_revision: number
  action: 'schedule' | 'cancel'
  created_at: string
  expires_at: string
  window: MaintenanceWindow
  state: 'preview' | 'applied' | 'expired'
  result: MaintenanceResult<P> | null
}
const action = (value: unknown): MaintenanceResult['action'] => {
  if (value !== 'schedule' && value !== 'cancel') throw refused()
  return value
}
function windowRecord(value: unknown): MaintenanceWindow {
  const row = object(value)
  if (
    !['planned_work', 'upgrade', 'investigation'].includes(String(row.reason)) ||
    typeof row.reason !== 'string'
  )
    throw refused()
  const result: MaintenanceWindow = {
    id: id(row.id),
    starts_at: time(row.starts_at),
    ends_at: time(row.ends_at),
    reason: row.reason as MaintenanceReason,
    cancelled_at: row.cancelled_at === null ? null : time(row.cancelled_at),
  }
  const duration = instant(result.ends_at) - instant(result.starts_at)
  if (
    duration < ONE_MINUTE_US ||
    duration > ONE_DAY_US ||
    (result.cancelled_at !== null && instant(result.cancelled_at) >= instant(result.ends_at))
  )
    throw refused()
  return result
}
function sameWindow(left: MaintenanceWindow, right: MaintenanceWindow) {
  return (
    left.id === right.id &&
    left.starts_at === right.starts_at &&
    left.ends_at === right.ends_at &&
    left.reason === right.reason
  )
}
export function parseMaintenanceState(value: unknown): MaintenanceState {
  const row = object(value)
  const result: MaintenanceState = {
    revision: integer(row.revision, 0, 200),
    scheduled_windows: integer(row.scheduled_windows, 0, 100),
    changed_at: row.changed_at === null ? null : time(row.changed_at),
    window: row.window === null ? null : windowRecord(row.window),
  }
  if (
    result.revision < result.scheduled_windows ||
    result.revision > result.scheduled_windows * 2 ||
    (result.revision === 0
      ? result.window !== null || result.changed_at !== null
      : result.window === null || result.changed_at === null)
  )
    throw refused()
  return result
}
export function parseMaintenanceResult(value: unknown): MaintenanceResult
export function parseMaintenanceResult<P extends string>(
  value: unknown,
  readProbe: (value: unknown) => P,
): MaintenanceResult<P>
export function parseMaintenanceResult(
  value: unknown,
  readProbe: (value: unknown) => string = probe,
): MaintenanceResult<string> {
  const row = object(value)
  const result: MaintenanceResult<string> = {
    id: id(row.id),
    probe: readProbe(row.probe),
    revision: integer(row.revision, 0, MAX_ALERT_REVISION),
    maintenance_revision: integer(row.maintenance_revision, 1, 200),
    action: action(row.action),
    changed_at: time(row.changed_at),
    window: windowRecord(row.window),
  }
  if (
    instant(result.changed_at) >= instant(result.window.ends_at) ||
    (result.action === 'schedule'
      ? result.window.id !== result.id || result.window.cancelled_at !== null
      : result.window.cancelled_at !== result.changed_at)
  )
    throw refused()
  return result
}
export function maintenanceResultMatches<P extends string>(
  result: MaintenanceResult<P>,
  preview: MaintenancePreview<P>,
) {
  return (
    result.id === preview.id &&
    result.probe === preview.probe &&
    result.revision === preview.revision &&
    result.maintenance_revision === preview.maintenance_revision + 1 &&
    result.action === preview.action &&
    sameWindow(result.window, preview.window) &&
    instant(result.changed_at) >= instant(preview.created_at) &&
    instant(result.changed_at) < instant(preview.expires_at) &&
    instant(result.changed_at) < instant(result.window.ends_at) &&
    (result.action === 'cancel'
      ? result.window.cancelled_at === result.changed_at
      : result.window.cancelled_at === null)
  )
}
export function parseMaintenancePreview(value: unknown): MaintenancePreview
export function parseMaintenancePreview<P extends string>(
  value: unknown,
  readProbe: (value: unknown) => P,
): MaintenancePreview<P>
export function parseMaintenancePreview(
  value: unknown,
  readProbe: (value: unknown) => string = probe,
): MaintenancePreview<string> {
  const row = object(value)
  if (
    !['preview', 'applied', 'expired'].includes(String(row.state)) ||
    typeof row.state !== 'string'
  )
    throw refused()
  const result: MaintenancePreview<string> = {
    id: id(row.id),
    probe: readProbe(row.probe),
    revision: integer(row.revision, 0, MAX_ALERT_REVISION),
    maintenance_revision: integer(row.maintenance_revision, 0, 199),
    action: action(row.action),
    created_at: time(row.created_at),
    expires_at: time(row.expires_at),
    window: windowRecord(row.window),
    state: row.state as MaintenancePreview['state'],
    result: row.result === null ? null : parseMaintenanceResult(row.result, readProbe),
  }
  const lead = instant(result.window.starts_at) - instant(result.created_at)
  if (
    instant(result.expires_at) - instant(result.created_at) !== PREVIEW_LIFETIME_US ||
    result.window.cancelled_at !== null ||
    instant(result.window.ends_at) <= instant(result.created_at) ||
    (result.action === 'schedule' &&
      (result.id !== result.window.id || lead < 0n || lead > SEVEN_DAYS_US)) ||
    (result.state === 'applied'
      ? result.result === null || !maintenanceResultMatches(result.result, result)
      : result.result !== null)
  )
    throw refused()
  return result
}
export function checkedMaintenanceReceipt<P extends string>(
  receipt: MaintenancePreview<P>,
  original: MaintenancePreview<P>,
) {
  if (
    receipt.id !== original.id ||
    receipt.probe !== original.probe ||
    receipt.revision !== original.revision ||
    receipt.maintenance_revision !== original.maintenance_revision ||
    receipt.action !== original.action ||
    receipt.created_at !== original.created_at ||
    receipt.expires_at !== original.expires_at ||
    !sameWindow(receipt.window, original.window) ||
    receipt.window.cancelled_at !== null ||
    (original.state === 'applied' && receipt.state !== 'applied') ||
    (receipt.state === 'applied'
      ? receipt.result === null || !maintenanceResultMatches(receipt.result, original)
      : !['preview', 'expired'].includes(receipt.state) || receipt.result !== null)
  )
    throw refused()
  return receipt
}
