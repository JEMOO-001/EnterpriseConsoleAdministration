import type { LogInspection } from './monitoring'
import type { UsageComparison } from './usage-comparison'
import { boundedSignal, consoleResult } from './session-read.ts'
import { baselineBoundary, comparisonBoundaryMatches } from './baseline-boundary.ts'

export interface UsageLogContext {
  comparison: UsageComparison
  logs: LogInspection
  checked_at: string
  source_association: 'unknown'
  interpretation: string[]
  hour_statistics?: unknown
}

export interface UsageLogContextResponse {
  report: UsageLogContext
  traceId: string | null
}

const sameInstant = (value: string | undefined, expected: number) =>
  typeof value === 'string' && Date.parse(value) === expected

function confirmSelection(
  report: UsageLogContext,
  source: string,
  reportRef: string,
  resourceRef: string,
  hour: string,
  boundary: string | null,
) {
  const comparison = report?.comparison
  const logs = report?.logs
  const start = Date.parse(hour)
  const end = start + 3_600_000
  if (
    !Number.isFinite(start) ||
    comparison?.source !== source ||
    comparison.report_ref !== reportRef ||
    comparison.resource_ref !== resourceRef ||
    comparison.metric !== 'RequestAvgResponseTime' ||
    comparison.unit !== 'seconds' ||
    comparison.resolution !== 'hourly' ||
    comparison.continuity !== 'unknown' ||
    !comparisonBoundaryMatches(comparison, boundary, hour) ||
    report.source_association !== 'unknown' ||
    !sameInstant(comparison.hour_start, start) ||
    !sameInstant(comparison.hour_end, end) ||
    !sameInstant(comparison.selected?.start_at, start) ||
    !sameInstant(comparison.selected?.end_at, end) ||
    logs?.result?.target !== source ||
    !sameInstant(logs.from_time, start) ||
    !sameInstant(logs.to_time, end) ||
    !Array.isArray(logs.result.logs) ||
    !logs.result.logs.every(
      (log) =>
        log.target === source &&
        ['WARNING', 'SEVERE'].includes(log.level) &&
        Date.parse(log.time) >= start &&
        Date.parse(log.time) < end,
    )
  )
    throw new Error('The Console did not return log context for the selected Server and UTC hour.')
}

export const usageLogContextApi = {
  read: async (
    source: string,
    report_ref: string,
    resource_ref: string,
    hour_start: string,
    signal: AbortSignal,
    baseline_since: string | null = null,
  ): Promise<UsageLogContextResponse> => {
    const bounded = boundedSignal(signal)
    bounded.throwIfAborted()
    const boundary = baselineBoundary(baseline_since, hour_start)
    if (boundary === undefined)
      throw new Error('Choose a valid UTC change boundary at or before the selected hour begins.')
    const params = new URLSearchParams({ source, report_ref, resource_ref, hour_start })
    if (boundary !== null) params.set('baseline_since', boundary)
    const response = await fetch(`/api/monitoring/history/log-context?${params}`, {
      signal: bounded,
      headers: { Accept: 'application/json', 'X-Console-Request': '1' },
    })
    bounded.throwIfAborted()
    const report = await consoleResult<UsageLogContext>(response)
    bounded.throwIfAborted()
    confirmSelection(report, source, report_ref, resource_ref, hour_start, boundary)
    const trace = response.headers.get('X-Console-Trace-ID')
    return {
      report: {
        ...report,
        comparison: {
          ...report.comparison,
          baseline_since: boundary,
          boundary_basis: boundary === null ? 'not_supplied' : 'operator_declared',
        },
      },
      traceId: trace && /^[a-f0-9]{32}$/.test(trace) ? trace : null,
    }
  },
}
