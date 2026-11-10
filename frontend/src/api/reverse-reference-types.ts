import type { PortalItem } from './content-types'

export type ReverseRunStatus = 'walking' | 'walk_finished' | 'blocked'
export type ReverseBlockedReason = 'tie_limit' | 'source_cap' | 'edge_cap'
export type ReverseBatchOutcome = 'advanced' | 'page_partial' | 'finished' | 'blocked'
export type ReverseMatchState = 'confirmed_now' | 'not_observed_now' | 'unknown_now'

/** One operator's private index run: historical progress, never current visibility or totals. */
export interface ReverseIndexRun {
  run_id: string
  revision: number
  status: ReverseRunStatus
  blocked_reason: ReverseBlockedReason | null
  tie_uncertain: boolean
  pages_completed: number
  sources: { parsed: number; limited: number; unsupported: number; unreadable: number }
  edges: number
  started_at: string
  updated_at: string
  finished_at: string | null
}

export interface ReverseIndexStatus {
  run: ReverseIndexRun | null
  page_size: number
  max_sources: number
  max_edges: number
  limitations: string[]
  checked_at: string
}

export interface ReverseBatchResult {
  outcome: ReverseBatchOutcome
  run: ReverseIndexRun
  checked_at: string
}

export interface ReverseRefreshResult {
  source_id: string
  run: ReverseIndexRun
  checked_at: string
}

export interface ReverseMatch {
  source: PortalItem
  state: ReverseMatchState
  paths: string[]
  /** Additional distinct paths were observed but omitted from the three-path display sample. */
  paths_truncated?: boolean
  observed_at: string
}

export interface UrlReferenceReport {
  target_url: string
  index: ReverseIndexRun
  matches: ReverseMatch[]
  start: number
  next_start: number | null
  withheld: boolean
  partial: boolean
  limitations: string[]
  scope: string
  checked_at: string
}

export interface ReverseReferenceReport {
  target: PortalItem
  run_id: string | null
  index: ReverseIndexRun | null
  matches: ReverseMatch[]
  start: number
  next_start: number | null
  withheld: boolean
  partial: boolean
  limitations: string[]
  scope: string
  checked_at: string
}
