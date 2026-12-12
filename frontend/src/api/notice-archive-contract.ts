import {
  object,
  id,
  integer,
  time,
  instant,
  refused,
  PREVIEW_LIFETIME_US,
} from './alert-contract-values.ts'
import { jobNoticePreview } from './job-notice-contract.ts'
import type { JobNoticePreview } from './job-notice-contract.ts'
import { certPreview } from './certificate-notice-contract.ts'
import type { CertNoticePreview } from './certificate-notice-contract.ts'

export type NoticeFamily = 'job' | 'certificate'
export type NoticeView = 'recent' | 'archived'
export type SavedNotice = JobNoticePreview | CertNoticePreview
export interface ArchiveCounts {
  family: NoticeFamily
  notice_count: number
  recent_count: number
  archived_count: number
  last_changed_at: string | null
}
export interface ArchiveState extends ArchiveCounts {
  checked_at: string
}
export interface NoticeArchiveResult {
  id: string
  family: NoticeFamily
  notice_ids: string[]
  changed_at: string
  after: ArchiveCounts
}
export interface NoticeArchivePreview {
  id: string
  family: NoticeFamily
  before: ArchiveCounts
  records: SavedNotice[]
  created_at: string
  expires_at: string
  state: 'preview' | 'applied' | 'expired'
  result: NoticeArchiveResult | null
}
export interface NoticeArchiveAttempt {
  id: string
  family: NoticeFamily
  requested_at: string
  proposal: NoticeArchivePreview
  outcome: NoticeArchivePreview | null
  limited: boolean
}
export interface ArchivePage<T> {
  family: NoticeFamily
  records: T[]
  start: number
  next_start: number
  limited: boolean
  checked_at: string
}
export interface CandidatePage extends ArchivePage<SavedNotice> {
  view: NoticeView
}
export function family(value: unknown): NoticeFamily {
  if (value !== 'job' && value !== 'certificate') throw refused()
  return value
}
export function view(value: unknown): NoticeView {
  if (value !== 'recent' && value !== 'archived') throw refused()
  return value
}
function bool(value: unknown): boolean {
  if (typeof value !== 'boolean') throw refused()
  return value
}
function identifiers(value: unknown): string[] {
  if (!Array.isArray(value) || !value.length || value.length > 20) throw refused()
  const ids = value.map(id)
  if (new Set(ids).size !== ids.length) throw refused()
  return ids
}
export function archiveCounts(value: unknown, expected: NoticeFamily): ArchiveCounts {
  const row = object(value),
    actual = family(row.family)
  const total = integer(row.notice_count, 0, 1100),
    recent = integer(row.recent_count, 0, 100),
    archived = integer(row.archived_count, 0, 1000)
  const last = row.last_changed_at === null ? null : time(row.last_changed_at)
  if (actual !== expected || total !== recent + archived || (total === 0) !== (last === null))
    throw refused()
  return {
    family: actual,
    notice_count: total,
    recent_count: recent,
    archived_count: archived,
    last_changed_at: last,
  }
}
export function archiveState(value: unknown, expected: NoticeFamily): ArchiveState {
  const row = object(value),
    counts = archiveCounts(row, expected),
    checked = time(row.checked_at)
  if (counts.last_changed_at && instant(counts.last_changed_at) > instant(checked)) throw refused()
  return { ...counts, checked_at: checked }
}
export function savedNotice(value: unknown, expected: NoticeFamily): SavedNotice {
  const record = expected === 'job' ? jobNoticePreview(value) : certPreview(value)
  if (record.state !== 'applied' || !record.result) throw refused()
  return record
}
export function archiveResult(value: unknown, expected: NoticeFamily): NoticeArchiveResult {
  const row = object(value),
    actual = family(row.family),
    ids = identifiers(row.notice_ids),
    changed = time(row.changed_at),
    after = archiveCounts(row.after, expected)
  if (
    actual !== expected ||
    after.last_changed_at === null ||
    instant(after.last_changed_at) !== instant(changed) ||
    after.archived_count < ids.length
  )
    throw refused()
  return { id: id(row.id), family: actual, notice_ids: ids, changed_at: changed, after }
}
export function archiveMatches(result: NoticeArchiveResult, original: NoticeArchivePreview) {
  return (
    result.id === original.id &&
    result.family === original.family &&
    JSON.stringify(result.notice_ids) === JSON.stringify(original.records.map((row) => row.id)) &&
    result.after.notice_count === original.before.notice_count &&
    result.after.recent_count === original.before.recent_count - original.records.length &&
    result.after.archived_count === original.before.archived_count + original.records.length &&
    instant(result.changed_at) >= instant(original.created_at) &&
    instant(result.changed_at) < instant(original.expires_at)
  )
}
export function archivePreview(value: unknown, expected: NoticeFamily): NoticeArchivePreview {
  const row = object(value),
    actual = family(row.family),
    before = archiveCounts(row.before, expected),
    created = time(row.created_at),
    expires = time(row.expires_at)
  if (!Array.isArray(row.records) || !row.records.length || row.records.length > 20) throw refused()
  const records = row.records.map((record) => savedNotice(record, expected))
  const state = row.state
  if (
    actual !== expected ||
    !['preview', 'applied', 'expired'].includes(String(state)) ||
    typeof state !== 'string' ||
    instant(expires) - instant(created) !== PREVIEW_LIFETIME_US ||
    before.last_changed_at === null ||
    instant(before.last_changed_at) > instant(created) ||
    records.length > before.recent_count ||
    before.archived_count + records.length > 1000 ||
    new Set(records.map((record) => record.id)).size !== records.length ||
    records.some((record) => instant(record.result!.evaluated_at) > instant(created))
  )
    throw refused()
  const result: NoticeArchivePreview = {
    id: id(row.id),
    family: actual,
    before,
    records,
    created_at: created,
    expires_at: expires,
    state: state as NoticeArchivePreview['state'],
    result: row.result === null ? null : archiveResult(row.result, expected),
  }
  if (
    result.state === 'applied'
      ? !result.result || !archiveMatches(result.result, result)
      : result.result !== null
  )
    throw refused()
  return result
}
export function checkedArchive(receipt: NoticeArchivePreview, original: NoticeArchivePreview) {
  const strip = (record: NoticeArchivePreview) => ({ ...record, state: 'preview', result: null })
  if (
    JSON.stringify(strip(receipt)) !== JSON.stringify(strip(original)) ||
    (original.state === 'expired' && receipt.state === 'preview') ||
    (original.state === 'applied' &&
      (receipt.state !== 'applied' ||
        JSON.stringify(receipt.result) !== JSON.stringify(original.result)))
  )
    throw refused()
  return receipt
}
export function archiveAttempt(value: unknown, expected: NoticeFamily): NoticeArchiveAttempt {
  const row = object(value),
    proposal = archivePreview(row.proposal, expected),
    requested = time(row.requested_at)
  const outcome = row.outcome === null ? null : archivePreview(row.outcome, expected),
    limited = bool(row.limited)
  if (
    id(row.id) !== proposal.id ||
    family(row.family) !== expected ||
    proposal.state !== 'preview' ||
    instant(requested) < instant(proposal.created_at) ||
    instant(requested) >= instant(proposal.expires_at)
  )
    throw refused()
  if (outcome) {
    checkedArchive(outcome, proposal)
    if (
      limited ||
      outcome.state !== 'applied' ||
      instant(outcome.result!.changed_at) < instant(requested)
    )
      throw refused()
  }
  return { id: proposal.id, family: expected, requested_at: requested, proposal, outcome, limited }
}
export function archivePage<T extends { id: string }>(
  value: unknown,
  expected: NoticeFamily,
  start: number,
  maximum: number,
  parse: (value: unknown) => T,
  recordedAt: (value: T) => string,
): ArchivePage<T> {
  const row = object(value),
    actual = integer(row.start, 0, maximum),
    next = row.next_start === -1 ? -1 : integer(row.next_start, 0, maximum),
    checked = time(row.checked_at),
    limited = bool(row.limited)
  if (
    family(row.family) !== expected ||
    actual !== start ||
    actual % 20 ||
    (next !== -1 && next !== start + 20) ||
    !Array.isArray(row.records) ||
    row.records.length > 20
  )
    throw refused()
  const records = row.records.map(parse)
  if (
    new Set(records.map((record) => record.id)).size !== records.length ||
    records.some(
      (record) =>
        instant(recordedAt(record)) > instant(checked) ||
        ('limited' in record && record.limited === true && !limited),
    ) ||
    (next !== -1 && !limited && records.length !== 20)
  )
    throw refused()
  return {
    family: expected,
    records,
    start: actual,
    next_start: next,
    checked_at: checked,
    limited,
  }
}
export function candidatePage(
  value: unknown,
  expected: NoticeFamily,
  selectedView: NoticeView,
  start: number,
): CandidatePage {
  const row = object(value)
  if (view(row.view) !== selectedView) throw refused()
  return {
    ...archivePage(
      row,
      expected,
      start,
      980,
      (value) => savedNotice(value, expected),
      (record) => record.result!.evaluated_at,
    ),
    view: selectedView,
  }
}
export function archiveHistory(value: unknown, expected: NoticeFamily, start: number) {
  return archivePage(
    value,
    expected,
    start,
    980,
    (value) => {
      const record = archivePreview(value, expected)
      if (record.state !== 'applied') throw refused()
      return record
    },
    (record) => record.result!.changed_at,
  )
}
export function archiveRequests(value: unknown, expected: NoticeFamily, start: number) {
  const page = archivePage(
    value,
    expected,
    start,
    2480,
    (value) => archiveAttempt(value, expected),
    (record) => record.requested_at,
  )
  if (
    page.records.some(
      (record) =>
        record.outcome && instant(record.outcome.result!.changed_at) > instant(page.checked_at),
    )
  )
    throw refused()
  return page
}
