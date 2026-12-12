import { authApi } from './auth.ts'
import { ConsoleReadError, boundedSignal, consoleResult } from './session-read.ts'
import {
  MAX_ALERT_REVISION,
  parseArchivePreview,
  parseArchiveResult,
} from './alert-archive-contract.ts'
export type { ArchivePreview, ArchiveResult } from './alert-archive-contract.ts'
import { parseMaintenancePreview, parseMaintenanceResult } from './alert-maintenance-contract.ts'
import type { MaintenanceState, MaintenanceChoice } from './alert-maintenance-contract.ts'
import { id as checkedId, integer, time, refused } from './alert-contract-values.ts'
import {
  alertStatus,
  alertHistory,
  alertEvaluation as evaluationRecord,
  alertPreview as evaluationPreview,
} from './alert-evaluation-contract.ts'
export type {
  MaintenanceState,
  MaintenanceChoice,
  MaintenancePreview,
  MaintenanceResult,
} from './alert-maintenance-contract.ts'

export const ALERT_EVALUATION_LIMIT = 100
export const ALERT_REVISION_LIMIT = MAX_ALERT_REVISION

export type Probe = 'portal' | 'sharing'
export interface Observation {
  job_id: string
  trace_id: string | null
  finished_at: string
  observed_at: string | null
  state: 'down' | 'healthy' | 'degraded' | 'unknown'
}
export interface Evidence {
  anchor_id: string
  observations: Observation[]
  decision: 'down' | 'healthy' | 'unknown'
}
export interface Evaluation {
  id: string
  probe: Probe
  revision: number
  evaluated_at: string
  evidence: Evidence
  outcome: 'opened' | 'recovered' | 'unchanged' | 'unknown'
  inbox: boolean
  suppressed?: boolean
  maintenance_window_id?: string | null
  alert_id: string | null
  active_alert: string | null
  active_since: string | null
}
export interface RuleState {
  probe: Probe
  revision: number
  retained_evaluations?: number
  archived_evaluations?: number
  maintenance?: MaintenanceState
  active_alert: string | null
  active_since: string | null
  active_evidence: Evidence | null
  last_evaluation: Evaluation | null
}
export interface AlertsStatus {
  rules: RuleState[]
  checked_at: string
  latest_job_id: string | null
}
export interface Preview {
  id: string
  probe: Probe
  revision: number
  created_at: string
  expires_at: string
  evidence: Evidence
  proposed: Evaluation['outcome']
  maintenance_revision?: number
  maintenance_window_id?: string | null
  suppressed?: boolean
  state: 'preview' | 'applied' | 'expired'
  result: Evaluation | null
}
export type HistoryView = 'recent' | 'archived'
export interface AlertHistory {
  view?: HistoryView
  events: Evaluation[]
  next_start: number
  checked_at: string
}

const id = (value: string) => /^[0-9a-f]{32}$/.test(value)
// At the ordinary limit this merely permits a preview; only the server can establish recovery.
export function canPreviewRule(rule: RuleState): boolean {
  const retained = rule.retained_evaluations ?? rule.revision
  if (
    !Number.isInteger(retained) ||
    retained < 0 ||
    retained > 101 ||
    (rule.archived_evaluations !== undefined &&
      (!Number.isInteger(rule.archived_evaluations) ||
        rule.archived_evaluations < 0 ||
        rule.archived_evaluations > 1000))
  )
    return false
  return (
    Number.isInteger(rule.revision) &&
    rule.revision >= 0 &&
    rule.revision < ALERT_REVISION_LIMIT &&
    (retained < ALERT_EVALUATION_LIMIT ||
      (retained === ALERT_EVALUATION_LIMIT &&
        typeof rule.active_alert === 'string' &&
        id(rule.active_alert)))
  )
}

const fallback =
  'The local alert request could not finish. Inspect status or its receipt before another evaluation.'

// A private refusal keeps its HTTP kind but never the text that came with it: a
// gateway or proxy body is upstream text, so the caller's safe message replaces it.
function privateRefusal(error: unknown, message: string): unknown {
  return error instanceof ConsoleReadError
    ? new ConsoleReadError(error.status, message, error.traceId)
    : error
}

async function read<T>(path: string, signal: AbortSignal, fallbackMessage = fallback): Promise<T> {
  const bounded = boundedSignal(signal)
  bounded.throwIfAborted()
  const response = await fetch(path, {
    credentials: 'same-origin',
    cache: 'no-store',
    signal: bounded,
    headers: { Accept: 'application/json', 'X-Console-Request': '1' },
  })
  bounded.throwIfAborted()
  try {
    const result = await consoleResult<T>(response, { activity: false, fallbackMessage })
    bounded.throwIfAborted()
    return result
  } catch (error) {
    throw privateRefusal(error, fallbackMessage)
  }
}

async function verifiedContext(context: string, signal: AbortSignal) {
  signal.throwIfAborted()
  const session = await authApi.session()
  signal.throwIfAborted()
  if (session.state !== 'authenticated' || session.context_id !== context)
    throw new Error('The signed-in account changed. Load your alert status again.')
  return session
}

async function change<T>(
  context: string,
  path: string,
  body: object,
  signal: AbortSignal,
  fallbackMessage = fallback,
) {
  const session = await verifiedContext(context, signal)
  const response = await fetch(path, {
    method: 'POST',
    credentials: 'same-origin',
    signal,
    headers: {
      Accept: 'application/json',
      'Content-Type': 'application/json',
      'X-CSRF-Token': session.csrf_token,
    },
    body: JSON.stringify(body),
  })
  signal.throwIfAborted()
  try {
    const result = await consoleResult<T>(response, { fallbackMessage })
    signal.throwIfAborted()
    return result
  } catch (error) {
    throw privateRefusal(error, fallbackMessage)
  }
}

export { read as readPrivateAlert, change as changePrivateAlert }

export const alertsApi = {
  inspection: async (context: string, signal: AbortSignal) => {
    await verifiedContext(context, signal)
    const [status, history] = await Promise.all([
      alertsApi.status(signal),
      alertsApi.history(0, signal),
    ])
    await verifiedContext(context, signal)
    return { status, history }
  },
  status: async (signal: AbortSignal) => {
    return alertStatus(await read<unknown>('/api/alerts', signal))
  },
  history: (start: number, signal: AbortSignal, view: HistoryView = 'recent') => {
    if (
      !['recent', 'archived'].includes(view) ||
      !Number.isInteger(start) ||
      start < 0 ||
      start > (view === 'recent' ? 200 : 2000) ||
      start % 20
    )
      throw new Error('Use a valid alert history page.')
    return read<AlertHistory>(
      `/api/alerts/history?start=${start}${view === 'archived' ? '&view=archived' : ''}`,
      signal,
    ).then((value) => alertHistory(value, start, view))
  },
  preview: (
    context: string,
    probe: Probe,
    anchor: string,
    revision: number,
    signal: AbortSignal,
  ) => {
    if (
      !['portal', 'sharing'].includes(probe) ||
      !id(anchor) ||
      !Number.isInteger(revision) ||
      revision < 0 ||
      revision >= ALERT_REVISION_LIMIT
    )
      throw new Error('Load a current alert policy and completed health job.')
    return change<Preview>(
      context,
      '/api/alerts/preview',
      { probe, anchor_id: anchor, revision },
      signal,
    ).then(evaluationPreview)
  },
  apply: (context: string, preview: string, signal: AbortSignal) => {
    if (!id(preview)) throw new Error('Use a valid alert preview.')
    return change<Evaluation>(
      context,
      '/api/alerts/evaluate',
      { preview_id: preview, confirm: true },
      signal,
    ).then(evaluationRecord)
  },
  receipt: (preview: string, signal: AbortSignal) => {
    if (!id(preview)) throw new Error('Use a valid alert receipt.')
    return read<Preview>(`/api/alerts/previews/${preview}`, signal).then(evaluationPreview)
  },
}

export const maintenanceApi = {
  preview: async (
    context: string,
    probe: Probe,
    revision: number,
    maintenanceRevision: number,
    choice: MaintenanceChoice,
    signal: AbortSignal,
  ) => {
    if (!['portal', 'sharing'].includes(probe)) throw refused()
    integer(revision, 0, ALERT_REVISION_LIMIT)
    integer(maintenanceRevision, 0, 199)
    const selection =
      choice.action === 'schedule'
        ? {
            action: 'schedule',
            starts_at: time(choice.starts_at),
            ends_at: time(choice.ends_at),
            reason: choice.reason,
          }
        : choice.action === 'cancel'
          ? { action: 'cancel', window_id: checkedId(choice.window_id) }
          : null
    if (
      !selection ||
      (choice.action === 'schedule' &&
        !['planned_work', 'upgrade', 'investigation'].includes(choice.reason))
    )
      throw refused()
    return parseMaintenancePreview(
      await change(
        context,
        '/api/alerts/maintenance/preview',
        { probe, revision, maintenance_revision: maintenanceRevision, ...selection },
        signal,
      ),
    )
  },
  apply: async (context: string, preview: string, signal: AbortSignal) =>
    parseMaintenanceResult(
      await change(
        context,
        '/api/alerts/maintenance/apply',
        { preview_id: checkedId(preview), confirm: true },
        signal,
      ),
    ),
  receipt: async (preview: string, signal: AbortSignal) =>
    parseMaintenancePreview(
      await read('/api/alerts/maintenance/previews/' + checkedId(preview), signal),
    ),
  record: async (preview: string, signal: AbortSignal) =>
    parseMaintenanceResult(
      await read('/api/alerts/maintenance/records/' + checkedId(preview), signal),
    ),
}

export const alertArchiveApi = {
  preview: async (context: string, probe: Probe, revision: number, signal: AbortSignal) => {
    if (
      !['portal', 'sharing'].includes(probe) ||
      !Number.isInteger(revision) ||
      revision < 0 ||
      revision >= ALERT_REVISION_LIMIT - 1
    )
      throw new Error('Load a current archive policy.')
    return parseArchivePreview(
      await change(context, '/api/alerts/archive/preview', { probe, revision }, signal),
    )
  },
  apply: async (context: string, preview: string, signal: AbortSignal) => {
    if (!id(preview)) throw new Error('Use a valid archive preview.')
    return parseArchiveResult(
      await change(
        context,
        '/api/alerts/archive/apply',
        { preview_id: preview, confirm: true },
        signal,
      ),
    )
  },
  receipt: async (preview: string, signal: AbortSignal) => {
    if (!id(preview)) throw new Error('Use a valid archive receipt.')
    return parseArchivePreview(await read('/api/alerts/archive/previews/' + preview, signal))
  },
  record: async (preview: string, signal: AbortSignal) => {
    if (!id(preview)) throw new Error('Use a valid archive record.')
    return parseArchiveResult(await read('/api/alerts/archive/records/' + preview, signal))
  },
}
