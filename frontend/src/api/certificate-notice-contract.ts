import { parseCertificateEvidence } from './certificate-evidence.ts'
import type { CertificateEvidence } from './certificate-evidence.ts'
import {
  object,
  id,
  integer,
  time,
  instant,
  refused,
  ONE_DAY_US,
  PREVIEW_LIFETIME_US,
  THIRTY_MINUTES_US,
} from './alert-contract-values.ts'
import {
  parseMaintenanceState,
  parseMaintenancePreview,
  parseMaintenanceResult,
  checkedMaintenanceReceipt,
  maintenanceResultMatches,
} from './alert-maintenance-contract.ts'
import type {
  MaintenanceState,
  MaintenancePreview,
  MaintenanceResult,
} from './alert-maintenance-contract.ts'

export type CertScope = 'cert_expiry'
export type CertMaintenancePreview = MaintenancePreview<CertScope>
export type CertMaintenanceResult = MaintenanceResult<CertScope>
export interface CertSource {
  job_id: string
  snapshot_id: string
  collected_at: string
  evidence: CertificateEvidence
  threshold: 'warning' | 'elevated' | 'critical'
}
export interface CertNoticeResult {
  id: string
  revision: number
  source: CertSource
  evaluated_at: string
  maintenance_revision: number
  maintenance_window_id: string | null
  suppressed: boolean
  inbox: boolean
}
export interface CertNoticePreview {
  id: string
  revision: number
  source: CertSource
  maintenance_revision: number
  maintenance_window_id: string | null
  suppressed: boolean
  created_at: string
  expires_at: string
  state: 'preview' | 'applied' | 'expired'
  result: CertNoticeResult | null
}
export interface CertPolicy {
  recent_notice_count?: number
  archived_notice_count?: number
  probe: CertScope
  revision: number
  last_evaluation: CertNoticeResult | null
  maintenance: MaintenanceState
  checked_at: string
}
export interface CertRequest {
  id: string
  requested_at: string
  proposal: CertNoticePreview
  outcome: CertNoticeResult | null
  limited: boolean
}
export interface CertMaintenanceRequest {
  id: string
  family: 'cert_maintenance'
  requested_at: string
  proposal: CertMaintenancePreview
  outcome: CertMaintenanceResult | null
  limited: boolean
}
export interface CertPage<T> {
  records: T[]
  start: number
  next_start: number
  limited: boolean
  checked_at: string
}
const bool = (value: unknown): boolean => {
  if (typeof value !== 'boolean') throw refused()
  return value
}
const scope = (value: unknown): CertScope => {
  if (value !== 'cert_expiry') throw refused()
  return value
}
export function certSource(value: unknown): CertSource {
  const row = object(value),
    evidence = parseCertificateEvidence(row.evidence)
  if (
    evidence.observed_at === null ||
    evidence.valid_until === null ||
    evidence.valid_from === null
  )
    throw refused()
  const remaining = instant(evidence.valid_until) - instant(evidence.observed_at)
  const threshold =
    remaining < 7n * ONE_DAY_US ? 'critical' : remaining < 14n * ONE_DAY_US ? 'elevated' : 'warning'
  const collected = time(row.collected_at)
  if (
    remaining >= 30n * ONE_DAY_US ||
    row.threshold !== threshold ||
    instant(collected) > instant(evidence.observed_at)
  )
    throw refused()
  return {
    job_id: id(row.job_id),
    snapshot_id: id(row.snapshot_id),
    collected_at: collected,
    evidence,
    threshold,
  }
}
export function certResult(value: unknown): CertNoticeResult {
  const row = object(value),
    source = certSource(row.source),
    evaluated = time(row.evaluated_at)
  const suppressed = bool(row.suppressed),
    inbox = bool(row.inbox),
    window = row.maintenance_window_id === null ? null : id(row.maintenance_window_id)
  const age = instant(evaluated) - instant(source.evidence.observed_at!)
  if (
    age < 0n ||
    age > THIRTY_MINUTES_US ||
    suppressed !== (window !== null) ||
    inbox === suppressed
  )
    throw refused()
  return {
    id: id(row.id),
    revision: integer(row.revision, 1, 1100),
    source,
    evaluated_at: evaluated,
    maintenance_revision: integer(row.maintenance_revision, 0, 200),
    maintenance_window_id: window,
    suppressed,
    inbox,
  }
}
export function certMatches(result: CertNoticeResult, original: CertNoticePreview) {
  return (
    result.id === original.id &&
    result.revision === original.revision + 1 &&
    JSON.stringify(result.source) === JSON.stringify(original.source) &&
    result.maintenance_revision === original.maintenance_revision &&
    result.maintenance_window_id === original.maintenance_window_id &&
    result.suppressed === original.suppressed &&
    instant(result.evaluated_at) >= instant(original.created_at) &&
    instant(result.evaluated_at) < instant(original.expires_at)
  )
}
export function certPreview(value: unknown): CertNoticePreview {
  const row = object(value),
    source = certSource(row.source),
    created = time(row.created_at),
    expires = time(row.expires_at)
  const state = row.state,
    suppressed = bool(row.suppressed),
    window = row.maintenance_window_id === null ? null : id(row.maintenance_window_id)
  const age = instant(created) - instant(source.evidence.observed_at!)
  if (
    !['preview', 'applied', 'expired'].includes(String(state)) ||
    typeof state !== 'string' ||
    instant(expires) - instant(created) !== PREVIEW_LIFETIME_US ||
    age < 0n ||
    age > THIRTY_MINUTES_US ||
    suppressed !== (window !== null)
  )
    throw refused()
  const result: CertNoticePreview = {
    id: id(row.id),
    revision: integer(row.revision, 0, 1099),
    source,
    maintenance_revision: integer(row.maintenance_revision, 0, 200),
    maintenance_window_id: window,
    suppressed,
    created_at: created,
    expires_at: expires,
    state: state as CertNoticePreview['state'],
    result: row.result === null ? null : certResult(row.result),
  }
  if (
    result.state === 'applied'
      ? !result.result || !certMatches(result.result, result)
      : result.result !== null
  )
    throw refused()
  return result
}
export function checkedCert(receipt: CertNoticePreview, original: CertNoticePreview) {
  const strip = (value: CertNoticePreview) => ({ ...value, state: 'preview', result: null })
  if (
    JSON.stringify(strip(receipt)) !== JSON.stringify(strip(original)) ||
    (original.state === 'applied' &&
      (receipt.state !== 'applied' ||
        JSON.stringify(receipt.result) !== JSON.stringify(original.result)))
  )
    throw refused()
  return receipt
}
export function certPolicy(value: unknown): CertPolicy {
  const row = object(value),
    revision = integer(row.revision, 0, 1100),
    checked = time(row.checked_at)
  const archived =
    row.archived_notice_count === undefined ? 0 : integer(row.archived_notice_count, 0, 1000)
  const recent =
    row.recent_notice_count === undefined
      ? revision - archived
      : integer(row.recent_notice_count, 0, 100)
  const last = row.last_evaluation === null ? null : certResult(row.last_evaluation),
    maintenance = parseMaintenanceState(row.maintenance)
  if (
    recent < 0 ||
    recent > 100 ||
    recent + archived !== revision ||
    (revision === 0) !== (last === null) ||
    (last && (last.revision > revision || instant(last.evaluated_at) > instant(checked))) ||
    (maintenance.changed_at !== null && instant(maintenance.changed_at) > instant(checked))
  )
    throw refused()
  return {
    probe: scope(row.probe),
    revision,
    ...(row.recent_notice_count !== undefined || row.archived_notice_count !== undefined
      ? { recent_notice_count: recent, archived_notice_count: archived }
      : {}),
    last_evaluation: last,
    maintenance,
    checked_at: checked,
  }
}
export function certMaintenanceResult(value: unknown): CertMaintenanceResult {
  const result = parseMaintenanceResult(value, scope)
  integer(result.revision, 0, 1100)
  return result
}
export function certMaintenancePreview(value: unknown): CertMaintenancePreview {
  const preview = parseMaintenancePreview(value, scope)
  integer(preview.revision, 0, 1100)
  return preview
}
export function checkedCertMaintenance(
  receipt: CertMaintenancePreview,
  original: CertMaintenancePreview,
) {
  checkedMaintenanceReceipt(receipt, original)
  if (
    original.state === 'applied' &&
    JSON.stringify(receipt.result) !== JSON.stringify(original.result)
  )
    throw refused()
  return receipt
}
export function certRequest(value: unknown): CertRequest {
  const row = object(value),
    proposal = certPreview(row.proposal),
    requested = time(row.requested_at)
  const outcome = row.outcome === null ? null : certResult(row.outcome),
    limited = bool(row.limited),
    identifier = id(row.id)
  if (
    identifier !== proposal.id ||
    proposal.state !== 'preview' ||
    proposal.result !== null ||
    instant(requested) < instant(proposal.created_at) ||
    instant(requested) >= instant(proposal.expires_at) ||
    (outcome &&
      (limited ||
        !certMatches(outcome, proposal) ||
        instant(outcome.evaluated_at) < instant(requested)))
  )
    throw refused()
  return { id: identifier, requested_at: requested, proposal, outcome, limited }
}
export function certMaintenanceRequest(value: unknown): CertMaintenanceRequest {
  const row = object(value),
    proposal = certMaintenancePreview(row.proposal),
    requested = time(row.requested_at)
  const outcome = row.outcome === null ? null : certMaintenanceResult(row.outcome),
    limited = bool(row.limited),
    identifier = id(row.id)
  if (
    row.family !== 'cert_maintenance' ||
    identifier !== proposal.id ||
    proposal.state !== 'preview' ||
    proposal.result !== null ||
    instant(requested) < instant(proposal.created_at) ||
    instant(requested) >= instant(proposal.expires_at) ||
    (outcome &&
      (limited ||
        !maintenanceResultMatches(outcome, proposal) ||
        instant(outcome.changed_at) < instant(requested)))
  )
    throw refused()
  return {
    family: 'cert_maintenance',
    id: identifier,
    requested_at: requested,
    proposal,
    outcome,
    limited,
  }
}
export function certPage<T extends { id: string }>(
  value: unknown,
  start: number,
  max: number,
  read: (value: unknown) => T,
  stamp: (record: T) => string,
): CertPage<T> {
  const row = object(value),
    actual = integer(row.start, 0, max),
    next = row.next_start === -1 ? -1 : integer(row.next_start, 0, max)
  if (
    actual !== start ||
    start % 20 ||
    (next !== -1 && next !== start + 20) ||
    !Array.isArray(row.records) ||
    row.records.length > 20
  )
    throw refused()
  const limited = bool(row.limited),
    checked = time(row.checked_at),
    records = row.records.map(read)
  if (
    new Set(records.map((r) => r.id)).size !== records.length ||
    (next !== -1 && records.length < 20 && !limited) ||
    records.some((r) => instant(stamp(r)) > instant(checked)) ||
    records.some(
      (r, i) =>
        i > 0 &&
        (instant(stamp(r)) > instant(stamp(records[i - 1])) ||
          (instant(stamp(r)) === instant(stamp(records[i - 1])) && r.id >= records[i - 1].id)),
    )
  )
    throw refused()
  return { records, start: actual, next_start: next, limited, checked_at: checked }
}
