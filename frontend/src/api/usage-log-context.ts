import type { LogInspection } from './monitoring'
import type { UsageComparison } from './usage-comparison'
import { consoleResult } from './session-read.ts'

export interface UsageLogContext {
  comparison: UsageComparison
  logs: LogInspection
  checked_at: string
  source_association: 'unknown'
  interpretation: string[]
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
  ): Promise<UsageLogContextResponse> => {
    const response = await fetch(
      `/api/monitoring/history/log-context?${new URLSearchParams({ source, report_ref, resource_ref, hour_start })}`,
      { signal, headers: { Accept: 'application/json', 'X-Console-Request': '1' } },
    )
    const report = await consoleResult<UsageLogContext>(response)
    confirmSelection(report, source, report_ref, resource_ref, hour_start)
    const trace = response.headers.get('X-Console-Trace-ID')
    return { report, traceId: trace && /^[a-f0-9]{32}$/.test(trace) ? trace : null }
  },
}
