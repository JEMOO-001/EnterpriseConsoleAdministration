import { readPortal } from './session-read.ts'
import { baselineBoundary, comparisonBoundaryMatches } from './baseline-boundary.ts'

export type ComparisonReason =
  | 'eligible'
  | 'not_retained'
  | 'invalid_retained_evidence'
  | 'incomplete_hour'
  | 'invalid_interval'
  | 'invalid_capture_time'
  | 'invalid_value'
  | 'unverified_unit'
  | 'before_declared_boundary'

export interface ComparisonHour {
  start_at: string
  end_at: string
  observed_at: string | null
  value_seconds: number | null
  eligible: boolean
  reason: ComparisonReason
}

export interface UsageComparison {
  source: string
  report_ref: string
  resource_ref: string
  metric: 'RequestAvgResponseTime'
  unit: 'seconds'
  resolution: 'hourly'
  hour_start: string
  hour_end: string
  source_checked_at: string
  baseline_since?: string | null
  boundary_basis?: 'operator_declared' | 'not_supplied'
  selected: ComparisonHour
  prior_hours: ComparisonHour[]
  baseline: {
    availability: 'available' | 'insufficient_history' | 'numeric_precision_unavailable'
    minimum_samples: number
    prior_week_limit: number
    candidate_count: number
    sample_count: number
    excluded_count: number
    median_seconds: number | null
  }
  comparison_availability:
    | 'available'
    | 'selected_hour_unavailable'
    | 'insufficient_history'
    | 'numeric_precision_unavailable'
  absolute_difference_seconds: number | null
  percent_difference: number | null
  percent_unavailable_reason:
    | 'zero_baseline'
    | 'selected_hour_unavailable'
    | 'insufficient_history'
    | 'numeric_precision_unavailable'
    | null
  continuity: 'unknown'
  interpretation: string[]
}

export const usageComparisonApi = {
  read: async (
    source: string,
    report_ref: string,
    resource_ref: string,
    hour_start: string,
    signal: AbortSignal,
    baseline_since: string | null = null,
  ) => {
    signal.throwIfAborted()
    const boundary = baselineBoundary(baseline_since, hour_start)
    if (boundary === undefined)
      throw new Error('Choose a valid UTC change boundary at or before the selected hour begins.')
    const params = new URLSearchParams({ source, report_ref, resource_ref, hour_start })
    if (boundary !== null) params.set('baseline_since', boundary)
    const report = await readPortal<UsageComparison>(
      `/api/monitoring/history/comparison?${params}`,
      signal,
    )
    signal.throwIfAborted()
    if (!comparisonBoundaryMatches(report, boundary, hour_start))
      throw new Error('The Console did not return the selected comparison change boundary.')
    return {
      ...report,
      baseline_since: boundary,
      boundary_basis:
        boundary === null ? ('not_supplied' as const) : ('operator_declared' as const),
    }
  },
}
