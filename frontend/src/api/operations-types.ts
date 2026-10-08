import type { HealthOverview } from './types'

export type TraceStatus = 'running' | 'succeeded' | 'failed' | 'cancelled' | 'interrupted'
export type JobStatus = TraceStatus | 'pending'
export type StepStatus =
  'pending' | 'running' | 'ok' | 'failed' | 'skipped' | 'cancelled' | 'interrupted'

export interface TraceSummary {
  id: string
  operation: string
  actor: string
  status: TraceStatus
  started_at: string
  finished_at: string | null
  duration_ms: number | null
  step_count: number
  summary: string
  job_id: string | null
}

export interface TraceStep {
  id: string
  number: number
  name: string
  status: StepStatus
  started_at: string | null
  finished_at: string | null
  duration_ms: number | null
  method: string | null
  endpoint: string | null
  target: string | null
  http_status: number | null
  arcgis_code: number | null
  error_class: string | null
  retries: number
  message: string
  recovery: string | null
}

export interface OperationsPage {
  total: number
  next_start: number
  checked_at: string
  scope: string
}

export interface TracesPage extends OperationsPage {
  traces: TraceSummary[]
}

export interface TraceDetail {
  trace: TraceSummary
  steps: TraceStep[]
  notes: string[]
  scope: string
}

export type CollectorKind =
  'portal_health' | 'enterprise_inventory' | 'monitoring_collection' | 'metric_collection'
export interface MonitoringCollectionResult {
  checked_at: string
  planned: number
  complete: boolean
  collections: {
    kind: 'logs' | 'usage'
    source: string
    collection_id: string
    complete: boolean
  }[]
}
export interface MetricCollectionResult {
  checked_at: string
  planned: number
  complete: boolean
  interpretation: string
  collections: {
    kind: 'database' | 'host'
    source: string
    collection_id: string
    complete: boolean
  }[]
}
interface CollectorJobBase {
  id: string
  actor: string
  status: JobStatus
  created_at: string
  started_at: string | null
  finished_at: string | null
  trace_id: string | null
  schedule_id: string | null
  attempt: number
  cancel_requested: boolean
  message: string
}
export type CollectorJob = CollectorJobBase &
  (
    | { kind: 'portal_health'; result: HealthOverview | null }
    | {
        kind: 'enterprise_inventory'
        result: {
          snapshot_id: string
          checked_at: string
          resources: number
          limited: boolean
          request_count: number
        } | null
      }
    | { kind: 'monitoring_collection'; result: MonitoringCollectionResult | null }
    | { kind: 'metric_collection'; result: MetricCollectionResult | null }
  )

export interface JobsPage extends OperationsPage {
  jobs: CollectorJob[]
}

export interface CollectorSchedule {
  id: string
  kind: CollectorKind
  actor: string
  interval_seconds: number
  enabled: boolean
  created_at: string
  updated_at: string
  next_run_at: string | null
  last_job_id: string | null
  last_run_at: string | null
}

export interface SchedulesPage {
  schedules: CollectorSchedule[]
  checked_at: string
  scope: string
}

export interface ConsoleSelfHealth {
  checked_at: string
  storage: {
    status: 'available' | 'unavailable'
    engine: 'sqlite' | 'postgresql'
    schema_version: string | null
    message: string
  }
  worker: {
    status: 'running' | 'stopped' | 'unavailable'
    pending: number | null
    running: number | null
    last_success_at: string | null
    last_failure_at: string | null
    last_interrupted_at: string | null
    message: string
  }
  limitations: string[]
  scope: string
}
