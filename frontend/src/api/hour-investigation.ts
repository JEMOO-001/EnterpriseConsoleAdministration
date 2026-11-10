import { loggingChangeHour, loggingChangesApi, type LoggingChanges } from './logging-changes.ts'
import { metricHistoryApi, type MetricCaptureHistory, type MetricKind } from './metric-history.ts'
import { ConsoleReadError } from './session-read.ts'
import { usageLogContextApi, type UsageLogContextResponse } from './usage-log-context.ts'
import { baselineBoundary } from './baseline-boundary.ts'

export interface HourEvidenceSelection {
  source: string
  report_ref: string
  resource_ref: string
  hour_start: string
  metric: { kind: MetricKind; source: string } | null
  baseline_since?: string | null
}

export type HourEvidenceSection<T> =
  { state: 'available'; data: T } | { state: 'unavailable'; description: string }

export type HourMetricSection =
  | HourEvidenceSection<MetricCaptureHistory>
  | { state: 'not_selected' | 'outside_retention'; description: string }

export interface HourInvestigationResult {
  selection: HourEvidenceSelection
  /** Browser collection completion time, not a synchronized native observation clock. */
  checked_at: string
  native: HourEvidenceSection<UsageLogContextResponse>
  metric: HourMetricSection
  audit: HourEvidenceSection<LoggingChanges>
}

const source = (value: unknown): value is string =>
  typeof value === 'string' && /^[a-z][a-z0-9_-]{0,47}$/.test(value)
const selectionError = 'Choose a visible Server resource and a completed UTC hour within 90 days.'
const endedMessage = 'The Console session ended. Sign in before collecting hour evidence again.'
export const hourEvidenceDescriptions = {
  native:
    'The Server usage and log section is unavailable; no conclusion can be drawn from this gap.',
  metric: 'The saved metric section is unavailable; no conclusion can be drawn from this gap.',
  audit:
    'The recorded Console event section is unavailable; no conclusion can be drawn from this gap.',
  not_selected: 'No metric source was selected. No saved metric request was sent.',
  outside_retention:
    'The selected hour is outside the 14-day metric capture window. No metric request was sent.',
} as const

/** Normalize only fixed selectors; never accept a destination, native resource URI or request body. */
export function hourEvidenceSelection(
  value: HourEvidenceSelection,
  now = Date.now(),
): HourEvidenceSelection | null {
  if (!value || typeof value !== 'object' || !Number.isFinite(now)) return null
  const hour =
    typeof value.hour_start === 'string' ? loggingChangeHour(value.hour_start, new Date(now)) : null
  const boundary = baselineBoundary(value.baseline_since, hour ?? '')
  if (
    !source(value.source) ||
    typeof value.report_ref !== 'string' ||
    !/^report-[a-f0-9]{16}$/.test(value.report_ref) ||
    typeof value.resource_ref !== 'string' ||
    !/^resource-[a-f0-9]{16}$/.test(value.resource_ref) ||
    hour === null ||
    boundary === undefined ||
    (value.metric !== null &&
      (!value.metric ||
        !['host', 'database'].includes(value.metric.kind) ||
        !source(value.metric.source)))
  )
    return null
  return {
    source: value.source,
    report_ref: value.report_ref,
    resource_ref: value.resource_ref,
    hour_start: hour,
    metric: value.metric === null ? null : { kind: value.metric.kind, source: value.metric.source },
    baseline_since: boundary,
  }
}

export const hourInvestigationApi = {
  async read(
    selection: HourEvidenceSelection,
    signal: AbortSignal,
  ): Promise<HourInvestigationResult> {
    signal.throwIfAborted()
    const now = Date.now()
    const selected = hourEvidenceSelection(selection, now)
    if (selected === null) throw new Error(selectionError)
    const child = new AbortController()
    const forwardAbort = () => child.abort(signal.reason)
    signal.addEventListener('abort', forwardAbort, { once: true })
    if (signal.aborted) forwardAbort()
    let sessionEnded = false
    async function section<T>(
      read: () => Promise<T>,
      description: string,
    ): Promise<HourEvidenceSection<T>> {
      try {
        child.signal.throwIfAborted()
        const data = await read()
        child.signal.throwIfAborted()
        return { state: 'available', data }
      } catch (error) {
        if (error instanceof ConsoleReadError && error.status === 401) {
          sessionEnded = true
          child.abort()
          throw new ConsoleReadError(401, endedMessage)
        }
        child.signal.throwIfAborted()
        if (error instanceof Error && error.name === 'AbortError') throw error
        return { state: 'unavailable', description }
      }
    }
    try {
      const metric = selected.metric
      const metricRead: Promise<HourMetricSection> =
        metric === null
          ? Promise.resolve({
              state: 'not_selected',
              description: hourEvidenceDescriptions.not_selected,
            })
          : Date.parse(selected.hour_start) < now - 14 * 86_400_000
            ? Promise.resolve({
                state: 'outside_retention',
                description: hourEvidenceDescriptions.outside_retention,
              })
            : section(
                () =>
                  metricHistoryApi.read(
                    metric.kind,
                    metric.source,
                    selected.hour_start,
                    child.signal,
                  ),
                hourEvidenceDescriptions.metric,
              )
      const [native, captured, audit] = await Promise.all([
        section(
          () =>
            usageLogContextApi.read(
              selected.source,
              selected.report_ref,
              selected.resource_ref,
              selected.hour_start,
              child.signal,
              selected.baseline_since ?? null,
            ),
          hourEvidenceDescriptions.native,
        ),
        metricRead,
        section(
          () => loggingChangesApi.read(selected.hour_start, child.signal),
          hourEvidenceDescriptions.audit,
        ),
      ])
      signal.throwIfAborted()
      child.signal.throwIfAborted()
      const completedAt = Date.now()
      if (hourEvidenceSelection(selected, completedAt) === null) throw new Error(selectionError)
      return {
        selection: selected,
        checked_at: new Date(completedAt).toISOString(),
        native,
        metric: captured,
        audit,
      }
    } catch (error) {
      signal.throwIfAborted()
      if (sessionEnded) throw new ConsoleReadError(401, endedMessage)
      child.abort()
      throw error
    } finally {
      signal.removeEventListener('abort', forwardAbort)
    }
  },
}
