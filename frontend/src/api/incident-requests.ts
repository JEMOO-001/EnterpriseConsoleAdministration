import { readRecordedAlert } from './alert-records.ts'
import { incidentPreview, incidentRecord, incidentResultMatches } from './incident-contract.ts'
import type { IncidentPreview, IncidentRecord } from './incident-contract.ts'
import { id, integer, object, time, instant, refused } from './alert-contract-values.ts'
export interface IncidentRequestRecord {
  id: string
  requested_at: string
  proposal: IncidentPreview
  outcome: IncidentRecord | null
  limited: boolean
}
export interface IncidentRequestPage {
  records: IncidentRequestRecord[]
  start: number
  next_start: number
  limited: boolean
  checked_at: string
}
export const INCIDENT_REQUEST_MAX = 12500
export function incidentRequest(value: unknown): IncidentRequestRecord {
  const row = object(value),
    proposal = incidentPreview(row.proposal)
  const identifier = id(row.id),
    requested = time(row.requested_at)
  const outcome = row.outcome === null ? null : incidentRecord(row.outcome)
  if (
    typeof row.limited !== 'boolean' ||
    identifier !== proposal.id ||
    proposal.state !== 'preview' ||
    proposal.result !== null ||
    instant(requested) < instant(proposal.created_at) ||
    instant(requested) >= instant(proposal.expires_at) ||
    (outcome !== null &&
      (row.limited ||
        !incidentResultMatches(outcome, proposal) ||
        instant(outcome.changed_at) < instant(requested)))
  )
    throw refused()
  return { id: identifier, requested_at: requested, proposal, outcome, limited: row.limited }
}
export function incidentRequestPage(value: unknown, start: number): IncidentRequestPage {
  const row = object(value),
    actual = integer(row.start, 0, INCIDENT_REQUEST_MAX)
  const next = row.next_start === -1 ? -1 : integer(row.next_start, 0, INCIDENT_REQUEST_MAX)
  if (
    actual !== start ||
    actual % 20 ||
    (next !== -1 && next !== start + 20) ||
    !Array.isArray(row.records) ||
    row.records.length > 20 ||
    typeof row.limited !== 'boolean'
  )
    throw refused()
  const records = row.records.map(incidentRequest),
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
  return { records, start: actual, next_start: next, limited: row.limited, checked_at: checked }
}
const unavailable =
  'The incident request is unavailable. Keep its outcome unknown; no action was resent.'
export const incidentRequestsApi = {
  page: async (context: string, start: number, signal: AbortSignal) => {
    integer(start, 0, INCIDENT_REQUEST_MAX)
    if (start % 20) throw refused()
    return incidentRequestPage(
      await readRecordedAlert(
        context,
        '/api/incidents/requests?start=' + start,
        signal,
        unavailable,
      ),
      start,
    )
  },
  record: async (context: string, identifier: string, signal: AbortSignal) => {
    id(identifier)
    const record = incidentRequest(
      await readRecordedAlert(
        context,
        '/api/incidents/requests/' + identifier,
        signal,
        unavailable,
      ),
    )
    if (record.id !== identifier) throw refused()
    return record
  },
}
