import type { UsageMetric } from './monitoring'
import { readPortal } from './session-read.ts'

export type HistoryResolution = 'five_minutes' | 'hourly'
export interface HistoryIdentity {
  source: string
  report_ref: string
  resource_ref: string
  metric: UsageMetric
  unit: 'requests' | 'instances' | 'seconds' | 'unverified'
  observed_at: string
}
export interface HistoryPolicy {
  raw_days: number
  bucket_days: number
  max_query_buckets: number
  max_materialized_buckets_per_series_read: number
  actor_series_cap: number
  portal_series_cap: number
  actor_native_slice_cap: number
  portal_native_slice_cap: number
  actor_bucket_cap: number
  portal_bucket_cap: number
}
export interface HistorySeriesCatalog {
  source: string
  report_ref: string
  source_checked_at: string
  identities: HistoryIdentity[]
  policy: HistoryPolicy
  limitations: string[]
}
export interface HistoryBucket {
  start_at: string
  end_at: string
  value: number | null
  complete: boolean
  covered_seconds: number
  native_slices: number
  missing_slices: number
  excluded_slices: number
  limitations: string[]
}
export interface UsageHistory {
  source: string
  report_ref: string
  resource_ref: string
  metric: UsageMetric
  unit: HistoryIdentity['unit']
  resolution: HistoryResolution
  from_time: string
  to_time: string
  complete: boolean
  buckets: HistoryBucket[]
  interpretation: string[]
  observed_at: string | null
  source_checked_at: string
  policy: HistoryPolicy
  limitations: string[]
}

export const historyApi = {
  series: (source: string, report_ref: string, signal: AbortSignal) =>
    readPortal<HistorySeriesCatalog>(
      `/api/monitoring/history/series?${new URLSearchParams({ source, report_ref })}`,
      signal,
    ),
  read: (params: URLSearchParams, signal: AbortSignal) =>
    readPortal<UsageHistory>(`/api/monitoring/history?${params}`, signal),
}
