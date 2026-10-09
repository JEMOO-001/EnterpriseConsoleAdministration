import { consoleResult, readPortal } from './session-read.ts'
import type {
  PerformanceProbeExecution,
  PerformanceProbeKind,
  PerformanceProbeResult,
  ServerInformationProbeResult,
} from './performance-probe-types'
import type { TraceStep, TraceSummary } from './operations-types'

export interface PerformanceStep {
  id: string
  number: number
  label: string
  status: TraceStep['status']
  started_at: string | null
  finished_at: string | null
  duration_ms: string | null
  wall_duration_ms: string | null
  timing_consistent: boolean
  http_status: number | null
  arcgis_code: number | null
  error_class: string | null
}

export interface OperationBaseline {
  availability: 'available' | 'insufficient_history'
  candidate_count: number
  eligible_count: number
  excluded_count: number
  sample_count: number
  minimum_samples: number
  sample_limit: number
  median_ms: string | null
  p95_ms: string | null
  first_completed_at: string | null
  last_completed_at: string | null
  sample_ids: string[]
  selection: string
  interpretation: string
}

export interface PerformanceDiagnosis {
  probe?: PerformanceProbeResult | null
  trace_id: string
  operation: string | null
  operation_title: string
  status: TraceSummary['status']
  checked_at: string
  started_at: string
  finished_at: string | null
  duration_ms: string | null
  wall_duration_ms: string | null
  steps: PerformanceStep[]
  omitted_step_count: number
  recorded_steps_complete: boolean
  wall_clock_gaps: {
    started_at: string
    finished_at: string
    wall_duration_ms: string
    interpretation: string
  }[]
  overlapping_steps: boolean
  timeline_consistent: boolean
  baseline: OperationBaseline
  findings: {
    code: string
    rank: number
    evidence: 'observed' | 'comparison'
    message: string
    step_ids: string[]
    error_class: string | null
    http_status: number | null
    arcgis_code: number | null
    duration_ms: string | null
  }[]
  limitations: string[]
}

export const performanceApi = {
  probe: async (
    kind: PerformanceProbeKind,
    signal: AbortSignal,
  ): Promise<PerformanceProbeExecution> => {
    const path =
      kind === 'portal-information'
        ? '/api/performance/probes/portal-information'
        : kind === 'portal-search'
          ? '/api/performance/probes/portal-search'
          : null
    if (path === null) throw new Error('Choose one of the two fixed Portal reads.')
    const response = await fetch(path, {
      signal,
      headers: { Accept: 'application/json', 'X-Console-Request': '1' },
    })
    return probeExecution<PerformanceProbeResult>(response)
  },
  serverInformation: async (
    source: string,
    signal: AbortSignal,
  ): Promise<PerformanceProbeExecution<ServerInformationProbeResult>> => {
    if (!/^[a-z][a-z0-9_-]{0,47}$/.test(source))
      throw new Error('Choose a configured Server source alias.')
    const response = await fetch(
      `/api/performance/probes/server-information?${new URLSearchParams({ source })}`,
      { signal, headers: { Accept: 'application/json', 'X-Console-Request': '1' } },
    )
    const execution = await probeExecution<ServerInformationProbeResult>(response)
    if (execution.result.kind !== 'server-information' || execution.result.source_key !== source)
      throw new Error('The Console did not return evidence for the selected Server source.')
    return execution
  },
  diagnosis: (id: string, signal: AbortSignal) =>
    readPortal<PerformanceDiagnosis>(`/api/performance/${encodeURIComponent(id)}`, signal),
}

async function probeExecution<Result extends PerformanceProbeResult>(
  response: Response,
): Promise<PerformanceProbeExecution<Result>> {
  const result = await consoleResult<Result>(response)
  const traceId = response.headers.get('x-console-trace-id') ?? ''
  if (!validPerformanceId(traceId))
    throw new Error(
      'The Console did not return a valid private trace reference. Check operation history before retrying.',
    )
  return { traceId, result }
}

export const validPerformanceId = (value: string) => /^[a-f0-9]{32}$/.test(value)
export const performanceDuration = (value: string | null) =>
  value === null ? 'Unknown' : `${value} ms`
