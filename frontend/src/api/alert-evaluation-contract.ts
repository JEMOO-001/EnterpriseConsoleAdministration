import type {
  AlertHistory,
  AlertsStatus,
  Evaluation,
  Evidence,
  HistoryView,
  Observation,
  Preview,
  RuleState,
} from './alerts.ts'
import { id, integer, object, probe, refused, time } from './alert-contract-values.ts'
import { MAX_ALERT_REVISION } from './alert-archive-contract.ts'
import { parseMaintenanceState } from './alert-maintenance-contract.ts'

function code<T extends string>(value: unknown, values: readonly T[]): T {
  if (typeof value !== 'string' || !values.includes(value as T)) throw refused()
  return value as T
}
const nullableId = (value: unknown) => (value === null ? null : id(value))
const nullableTime = (value: unknown) => (value === null ? null : time(value))
function boolean(value: unknown): boolean {
  if (typeof value !== 'boolean') throw refused()
  return value
}
function list<T>(value: unknown, maximum: number, parse: (value: unknown) => T): T[] {
  if (!Array.isArray(value) || value.length > maximum) throw refused()
  return value.map(parse)
}
// Keep server microseconds at half-open preview boundaries rather than rounding them to milliseconds.
function instant(value: string): bigint {
  const fraction = /\.(\d{1,6})/.exec(value)?.[1] ?? ''
  return BigInt(Date.parse(value.slice(0, 19) + 'Z')) * 1000n + BigInt(fraction.padEnd(6, '0'))
}
function observation(value: unknown): Observation {
  const row = object(value)
  return {
    job_id: id(row.job_id),
    trace_id: row.trace_id == null ? null : id(row.trace_id),
    finished_at: time(row.finished_at),
    observed_at: row.observed_at == null ? null : time(row.observed_at),
    state: code(row.state, ['down', 'healthy', 'degraded', 'unknown']),
  }
}
export function alertEvidence(value: unknown): Evidence {
  const row = object(value)
  return {
    anchor_id: id(row.anchor_id),
    decision: code(row.decision, ['down', 'healthy', 'unknown']),
    observations: list(row.observations, 3, observation),
  }
}
function notification(row: Record<string, unknown>, outcome: Evaluation['outcome']) {
  const suppressed = row.suppressed === undefined ? false : boolean(row.suppressed)
  const maintenance_window_id =
    row.maintenance_window_id === undefined ? null : nullableId(row.maintenance_window_id)
  if (
    suppressed
      ? !['opened', 'recovered'].includes(outcome) || maintenance_window_id === null
      : maintenance_window_id !== null
  )
    throw refused()
  return { suppressed, maintenance_window_id }
}
export function alertEvaluation(value: unknown): Evaluation {
  const row = object(value),
    outcome = code(row.outcome, ['opened', 'recovered', 'unchanged', 'unknown'])
  const result: Evaluation = {
    id: id(row.id),
    probe: probe(row.probe),
    revision: integer(row.revision, 1, MAX_ALERT_REVISION),
    evaluated_at: time(row.evaluated_at),
    evidence: alertEvidence(row.evidence),
    outcome,
    inbox: boolean(row.inbox),
    ...notification(row, outcome),
    alert_id: nullableId(row.alert_id),
    active_alert: nullableId(row.active_alert),
    active_since: nullableTime(row.active_since),
  }
  if (
    (result.active_alert === null) !== (result.active_since === null) ||
    result.inbox !== (['opened', 'recovered'].includes(outcome) && !result.suppressed) ||
    (outcome === 'opened' &&
      (result.active_alert !== result.id || result.alert_id !== result.id)) ||
    (outcome === 'recovered' && (result.active_alert !== null || result.alert_id === null)) ||
    (!['opened', 'recovered'].includes(outcome) && result.alert_id !== result.active_alert)
  )
    throw refused()
  return result
}
function rule(value: unknown): RuleState {
  const row = object(value)
  const result: RuleState = {
    probe: probe(row.probe),
    revision: integer(row.revision, 0, MAX_ALERT_REVISION),
    retained_evaluations: integer(row.retained_evaluations, 0, 101),
    archived_evaluations: integer(row.archived_evaluations, 0, 1000),
    maintenance: parseMaintenanceState(row.maintenance),
    active_alert: nullableId(row.active_alert),
    active_since: nullableTime(row.active_since),
    active_evidence: row.active_evidence === null ? null : alertEvidence(row.active_evidence),
    last_evaluation: row.last_evaluation === null ? null : alertEvaluation(row.last_evaluation),
  }
  if (
    (result.active_alert === null) !== (result.active_since === null) ||
    (result.active_alert === null) !== (result.active_evidence === null) ||
    (result.last_evaluation !== null &&
      (result.last_evaluation.probe !== result.probe ||
        result.last_evaluation.revision > result.revision ||
        result.last_evaluation.active_alert !== result.active_alert ||
        result.last_evaluation.active_since !== result.active_since)) ||
    (result.last_evaluation === null &&
      (result.revision !== 0 ||
        result.retained_evaluations !== 0 ||
        result.archived_evaluations !== 0 ||
        result.active_alert !== null))
  )
    throw refused()
  return result
}
export function alertStatus(value: unknown): AlertsStatus {
  const row = object(value),
    rules = list(row.rules, 2, rule)
  if (rules.length !== 2 || new Set(rules.map((rule) => rule.probe)).size !== 2) throw refused()
  return { rules, checked_at: time(row.checked_at), latest_job_id: nullableId(row.latest_job_id) }
}
export function alertHistory(value: unknown, start: number, view: HistoryView): AlertHistory {
  const row = object(value),
    actualView = code(row.view === undefined ? 'recent' : row.view, ['recent', 'archived'])
  const events = list(row.events, 20, alertEvaluation)
  const next =
    row.next_start === -1 ? -1 : integer(row.next_start, 0, view === 'recent' ? 200 : 2000)
  if (
    actualView !== view ||
    (next !== -1 && next !== start + 20) ||
    new Set(events.map((event) => event.id)).size !== events.length
  )
    throw refused()
  return { view: actualView, events, next_start: next, checked_at: time(row.checked_at) }
}
export function alertPreview(value: unknown): Preview {
  const row = object(value),
    proposed = code(row.proposed, ['opened', 'recovered', 'unchanged', 'unknown'])
  const result: Preview = {
    id: id(row.id),
    probe: probe(row.probe),
    revision: integer(row.revision, 0, MAX_ALERT_REVISION - 1),
    created_at: time(row.created_at),
    expires_at: time(row.expires_at),
    evidence: alertEvidence(row.evidence),
    proposed,
    maintenance_revision: integer(
      row.maintenance_revision === undefined ? 0 : row.maintenance_revision,
      0,
      200,
    ),
    ...notification(row, proposed),
    state: code(row.state, ['preview', 'applied', 'expired']),
    result: row.result === null ? null : alertEvaluation(row.result),
  }
  const event = result.result
  if (
    instant(result.expires_at) - instant(result.created_at) !== 120_000_000n ||
    (result.state === 'applied'
      ? event === null ||
        event.probe !== result.probe ||
        event.revision !== result.revision + 1 ||
        event.evidence.anchor_id !== result.evidence.anchor_id ||
        event.outcome !== proposed ||
        event.suppressed !== result.suppressed ||
        event.maintenance_window_id !== result.maintenance_window_id ||
        instant(event.evaluated_at) < instant(result.created_at) ||
        instant(event.evaluated_at) >= instant(result.expires_at)
      : event !== null)
  )
    throw refused()
  return result
}
