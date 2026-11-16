import type { Probe } from './alerts.ts'
import {
  object,
  id,
  integer,
  probe,
  time,
  refused,
  instant,
  PREVIEW_LIFETIME_US,
} from './alert-contract-values.ts'

export const MAX_ALERT_REVISION = 2_147_483_647
export interface ArchiveResult {
  id: string
  probe: Probe
  revision: number
  archived_at: string
  event_ids: string[]
  moved_count: number
  retained_evaluations: number
  archived_evaluations: number
}
export interface ArchivePreview {
  id: string
  probe: Probe
  revision: number
  created_at: string
  expires_at: string
  event_ids: string[]
  retained_evaluations: number
  archived_evaluations: number
  active_alert: string | null
  latest_event_id: string
  state: 'preview' | 'applied' | 'expired'
  result: ArchiveResult | null
}
function ids(value: unknown): string[] {
  if (!Array.isArray(value) || !value.length || value.length > 100) throw refused()
  const result = value.map(id)
  if (new Set(result).size !== result.length) throw refused()
  return result
}
export function parseArchiveResult(value: unknown): ArchiveResult {
  const row = object(value)
  const result: ArchiveResult = {
    id: id(row.id),
    probe: probe(row.probe),
    revision: integer(row.revision, 1, MAX_ALERT_REVISION),
    archived_at: time(row.archived_at),
    event_ids: ids(row.event_ids),
    moved_count: integer(row.moved_count, 1, 100),
    retained_evaluations: integer(row.retained_evaluations, 1, 101),
    archived_evaluations: integer(row.archived_evaluations, 1, 1000),
  }
  if (
    result.moved_count !== result.event_ids.length ||
    result.archived_evaluations < result.moved_count
  )
    throw refused()
  return result
}
export function archiveResultMatches(result: ArchiveResult, preview: ArchivePreview): boolean {
  return (
    result.id === preview.id &&
    result.probe === preview.probe &&
    result.revision === preview.revision + 1 &&
    instant(result.archived_at) >= instant(preview.created_at) &&
    instant(result.archived_at) < instant(preview.expires_at) &&
    result.moved_count === preview.event_ids.length &&
    result.event_ids.length === preview.event_ids.length &&
    result.event_ids.every((value, index) => value === preview.event_ids[index]) &&
    result.retained_evaluations === preview.retained_evaluations - result.moved_count &&
    result.archived_evaluations === preview.archived_evaluations + result.moved_count
  )
}
export function parseArchivePreview(value: unknown): ArchivePreview {
  const row = object(value)
  if (row.state !== 'preview' && row.state !== 'applied' && row.state !== 'expired') throw refused()
  const result: ArchivePreview = {
    id: id(row.id),
    probe: probe(row.probe),
    revision: integer(row.revision, 0, MAX_ALERT_REVISION - 2),
    created_at: time(row.created_at),
    expires_at: time(row.expires_at),
    event_ids: ids(row.event_ids),
    retained_evaluations: integer(row.retained_evaluations, 1, 101),
    archived_evaluations: integer(row.archived_evaluations, 0, 1000),
    active_alert: row.active_alert === null ? null : id(row.active_alert),
    latest_event_id: id(row.latest_event_id),
    state: row.state as ArchivePreview['state'],
    result: row.result === null ? null : parseArchiveResult(row.result),
  }
  if (
    instant(result.expires_at) - instant(result.created_at) !== PREVIEW_LIFETIME_US ||
    result.event_ids.includes(result.latest_event_id) ||
    (result.active_alert !== null && result.event_ids.includes(result.active_alert)) ||
    result.event_ids.length >= result.retained_evaluations ||
    result.archived_evaluations + result.event_ids.length > 1000 ||
    (result.state === 'applied'
      ? result.result === null || !archiveResultMatches(result.result, result)
      : result.result !== null)
  )
    throw refused()
  return result
}
export function checkedArchiveReceipt(
  receipt: ArchivePreview,
  original: ArchivePreview,
): ArchivePreview {
  if (
    receipt.id !== original.id ||
    receipt.probe !== original.probe ||
    receipt.revision !== original.revision ||
    receipt.created_at !== original.created_at ||
    receipt.expires_at !== original.expires_at ||
    receipt.active_alert !== original.active_alert ||
    receipt.latest_event_id !== original.latest_event_id ||
    receipt.retained_evaluations !== original.retained_evaluations ||
    receipt.archived_evaluations !== original.archived_evaluations ||
    receipt.event_ids.length !== original.event_ids.length ||
    receipt.event_ids.some((value, index) => value !== original.event_ids[index]) ||
    (original.state === 'applied' &&
      (receipt.state !== 'applied' ||
        JSON.stringify(receipt.result) !== JSON.stringify(original.result))) ||
    (receipt.state === 'applied'
      ? receipt.result === null || !archiveResultMatches(receipt.result, original)
      : !['preview', 'expired'].includes(receipt.state) || receipt.result !== null)
  )
    throw refused()
  return receipt
}
