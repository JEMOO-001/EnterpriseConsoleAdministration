import { readRecordedAlert } from './alert-records.ts'
import {
  parseArchivePreview,
  parseArchiveResult,
  archiveResultMatches,
} from './alert-archive-contract.ts'
import type { ArchivePreview, ArchiveResult } from './alert-archive-contract.ts'
import { object, id, integer, time, instant, refused } from './alert-contract-values.ts'

export interface ArchiveRequestRecord {
  id: string
  requested_at: string
  proposal: ArchivePreview
  outcome: ArchiveResult | null
  limited: boolean
}
export interface ArchiveRequestPage {
  records: ArchiveRequestRecord[]
  start: number
  next_start: number
  limited: boolean
  checked_at: string
}
export const ARCHIVE_REQUEST_MAX = 2500
export function archiveRequest(value: unknown): ArchiveRequestRecord {
  const row = object(value),
    proposal = parseArchivePreview(row.proposal)
  const requested = time(row.requested_at),
    identifier = id(row.id)
  const outcome = row.outcome === null ? null : parseArchiveResult(row.outcome)
  if (
    typeof row.limited !== 'boolean' ||
    identifier !== proposal.id ||
    proposal.state !== 'preview' ||
    proposal.result !== null ||
    instant(requested) < instant(proposal.created_at) ||
    instant(requested) >= instant(proposal.expires_at) ||
    (outcome !== null &&
      (row.limited ||
        !archiveResultMatches(outcome, proposal) ||
        instant(outcome.archived_at) < instant(requested)))
  )
    throw refused()
  return { id: identifier, requested_at: requested, proposal, outcome, limited: row.limited }
}
export function archiveRequestPage(value: unknown, start: number): ArchiveRequestPage {
  const row = object(value),
    actual = integer(row.start, 0, ARCHIVE_REQUEST_MAX)
  const next = row.next_start === -1 ? -1 : integer(row.next_start, 0, ARCHIVE_REQUEST_MAX)
  if (
    actual !== start ||
    actual % 20 ||
    (next !== -1 && next !== start + 20) ||
    !Array.isArray(row.records) ||
    row.records.length > 20 ||
    typeof row.limited !== 'boolean'
  )
    throw refused()
  const records = row.records.map(archiveRequest),
    checked = time(row.checked_at)
  if (
    new Set(records.map((record) => record.id)).size !== records.length ||
    (next !== -1 && records.length < 20 && !row.limited) ||
    records.some(
      (record) =>
        (record.limited && !row.limited) ||
        instant(record.requested_at) > instant(checked) ||
        (record.outcome !== null && instant(record.outcome.archived_at) > instant(checked)),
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
  return { records, start: actual, next_start: next, limited: row.limited, checked_at: checked }
}
const unavailable =
  'The archive request is unavailable. Keep its outcome unknown; no archive was resent.'
export const archiveRequestsApi = {
  page: async (context: string, start: number, signal: AbortSignal) => {
    integer(start, 0, ARCHIVE_REQUEST_MAX)
    if (start % 20) throw refused()
    return archiveRequestPage(
      await readRecordedAlert(
        context,
        '/api/alerts/archive/requests?start=' + start,
        signal,
        unavailable,
      ),
      start,
    )
  },
  record: async (context: string, identifier: string, signal: AbortSignal) => {
    id(identifier)
    const record = archiveRequest(
      await readRecordedAlert(
        context,
        '/api/alerts/archive/requests/' + identifier,
        signal,
        unavailable,
      ),
    )
    if (record.id !== identifier) throw refused()
    return record
  },
}
