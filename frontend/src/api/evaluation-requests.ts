import { object, id, integer, time, refused } from './alert-contract-values.ts'
import { alertPreview } from './alert-evaluation-contract.ts'
import type { Preview } from './alerts.ts'

export interface EvaluationRequest {
  id: string
  requested_at: string
  proposal: Preview
  outcome: Preview | null
  limited: boolean
}
export interface EvaluationRequestPage {
  records: EvaluationRequest[]
  start: number
  next_start: number
  limited: boolean
  checked_at: string
}
export const REQUEST_START_MAX = 2500
function instant(value: string): bigint {
  const fraction = /\.(\d{1,6})/.exec(value)?.[1] ?? ''
  return BigInt(Date.parse(value.slice(0, 19) + 'Z')) * 1000n + BigInt(fraction.padEnd(6, '0'))
}
export function sameEvaluationProposal(left: Preview, right: Preview): boolean {
  const original = (value: Preview) => alertPreview({ ...value, state: 'preview', result: null })
  return JSON.stringify(original(left)) === JSON.stringify(original(right))
}
export function evaluationRequest(value: unknown): EvaluationRequest {
  const row = object(value),
    identifier = id(row.id),
    requested = time(row.requested_at)
  const proposal = alertPreview(row.proposal),
    outcome = row.outcome === null ? null : alertPreview(row.outcome)
  if (
    identifier !== proposal.id ||
    typeof row.limited !== 'boolean' ||
    proposal.state !== 'preview' ||
    proposal.result !== null ||
    instant(requested) < instant(proposal.created_at) ||
    instant(requested) >= instant(proposal.expires_at)
  )
    throw refused()
  if (
    outcome &&
    (row.limited ||
      outcome.state !== 'applied' ||
      !outcome.result ||
      !sameEvaluationProposal(outcome, proposal) ||
      JSON.stringify(outcome.result.evidence) !== JSON.stringify(proposal.evidence) ||
      instant(outcome.result.evaluated_at) < instant(requested))
  )
    throw refused()
  return { id: identifier, requested_at: requested, proposal, outcome, limited: row.limited }
}
export function evaluationRequestPage(value: unknown, start: number): EvaluationRequestPage {
  const row = object(value),
    actual = integer(row.start, 0, REQUEST_START_MAX),
    next = row.next_start === -1 ? -1 : integer(row.next_start, 0, REQUEST_START_MAX),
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
  const records = row.records.map(evaluationRequest)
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
