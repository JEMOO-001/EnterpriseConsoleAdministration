export const cohortVersion = 'service-query-observed-v1' as const

export interface CohortQuery {
  probe: string
  source: string
  version: typeof cohortVersion
  status: 'completed' | 'failed'
  checked_at: string
  duration_ms: string | null
  http_status: number | null
  returned_count: 0 | null
}

export type CohortReason =
  | 'pending'
  | 'admitted'
  | 'observation_unavailable'
  | 'observations_changed'
  | 'query_failed'
  | 'clock_changed'
  | 'overlap'
  | 'superseded'
  | 'trace_not_successful'
  | 'capture_missing'
  | 'predecessor_gap'

export interface CohortBaseline {
  status: 'available' | 'unavailable'
  reason:
    'available' | 'insufficient_history' | 'selected_ineligible' | 'pending' | 'capture_missing'
  sample_count: number
  minimum_samples: 5
  maximum_samples: 50
  median_duration_ms: string | null
  difference_ms: string | null
  oldest_sample_at: string | null
  newest_sample_at: string | null
}

export interface CohortReport {
  trace_id: string
  probe: string
  source: string
  version: typeof cohortVersion
  query: CohortQuery | null
  started_at: string
  completed_at: string | null
  eligibility: 'eligible' | 'ineligible' | 'pending'
  reason: CohortReason
  baseline: CohortBaseline
  basis: 'sampled_registration_lifecycle_layer_agreement'
  physical_continuity: 'not_established'
}

export interface CohortExecution {
  traceId: string
  query: CohortQuery
  report: CohortReport | null
  reportUnavailable: boolean
}
