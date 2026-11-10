import { object, id, integer, time, refused } from './alert-contract-values.ts'
import { jobNoticePreview, checkedNotice, instant } from './job-notice-contract.ts'
import type { JobNoticePreview } from './job-notice-contract.ts'

export interface JobNoticeAttempt {
  id: string
  requested_at: string
  proposal: JobNoticePreview
  outcome: JobNoticePreview | null
  limited: boolean
}
export interface JobAttemptHistory {
  records: JobNoticeAttempt[]
  start: number
  next_start: number
  limited: boolean
  checked_at: string
}
export function jobNoticeAttempt(value: unknown): JobNoticeAttempt {
  const row = object(value),
    identifier = id(row.id),
    requested = time(row.requested_at)
  const proposal = jobNoticePreview(row.proposal)
  const outcome = row.outcome === null ? null : jobNoticePreview(row.outcome)
  if (
    typeof row.limited !== 'boolean' ||
    identifier !== proposal.id ||
    proposal.state !== 'preview' ||
    proposal.result !== null ||
    instant(requested) < instant(proposal.created_at) ||
    instant(requested) >= instant(proposal.expires_at)
  )
    throw refused()
  if (outcome) {
    checkedNotice(outcome, proposal)
    if (
      row.limited ||
      outcome.state !== 'applied' ||
      !outcome.result ||
      instant(outcome.result.evaluated_at) < instant(requested)
    )
      throw refused()
  }
  return { id: identifier, requested_at: requested, proposal, outcome, limited: row.limited }
}
export function jobAttemptHistory(value: unknown, start: number): JobAttemptHistory {
  const row = object(value),
    actual = integer(row.start, 0, 1240),
    next = row.next_start === -1 ? -1 : integer(row.next_start, 0, 1240),
    checked = time(row.checked_at)
  if (
    actual !== start ||
    actual % 20 ||
    (next !== -1 && next !== start + 20) ||
    typeof row.limited !== 'boolean' ||
    !Array.isArray(row.records) ||
    row.records.length > 20
  )
    throw refused()
  const records = row.records.map(jobNoticeAttempt)
  if (
    new Set(records.map((record) => record.id)).size !== records.length ||
    records.some(
      (record) =>
        instant(record.requested_at) > instant(checked) ||
        (record.outcome?.result &&
          instant(record.outcome.result.evaluated_at) > instant(checked)) ||
        (record.limited && !row.limited),
    ) ||
    (next !== -1 && !row.limited && records.length !== 20)
  )
    throw refused()
  return { records, start: actual, next_start: next, limited: row.limited, checked_at: checked }
}
