export type Sharing = 'public' | 'org' | 'shared' | 'private' | 'unknown'
export interface PortalItem {
  id: string
  title: string
  item_type: string
  owner: string
  sharing: Sharing
  modified_ms: number | null
  // Created time from Portal, when it reported one; null means unknown.
  created_ms: number | null
  // Owner-folder title from the owner's folder list; "" means the root
  // folder (no folder), null means the title could not be established.
  folder: string | null
  tags: string[]
  url: string | null
  portal_item_url: string
}
export interface Reference {
  kind: 'item' | 'url'
  target: string
  path: string
}
export interface ContentPage {
  items: PortalItem[]
  total: number
  next_start: number
  start: number
  scope: string
  checked_at: string
}
export interface ItemDetail {
  item: PortalItem
  references: Reference[]
  data_status: 'parsed' | 'not_applicable' | 'unsupported' | 'unavailable'
  notes: string[]
  checked_at: string
  scope: string
  metadata_checks?: ItemMetadataCheck[] | null
}
export interface DependencyNode {
  key: string
  kind: 'item' | 'url'
  target: string
  depth: number
  state: 'observed' | 'unavailable' | 'unverified'
  item: PortalItem | null
  data_status: string
  message: string
}
export interface DependencyReport {
  root_id: string
  nodes: DependencyNode[]
  edges: { source: string; target: string; path: string }[]
  truncated: boolean
  warnings: string[]
  scope: string
  checked_at: string
  max_depth: number
  max_nodes: number
  sharing_checks?: import('./dependency-sharing').DependencySharingCheck[] | null
}
export interface AccessReport {
  item_id: string
  audience: 'public' | 'named_user'
  username: string | null
  verdict: 'blocked_by_sharing' | 'incomplete' | 'sharing_consistent'
  subject: AccessSubject | null
  steps: {
    node_key: string
    title: string
    path: string[]
    finding: 'sharing_allows' | 'sharing_blocks' | 'unknown'
    evidence: string
    next_step: string
    matched_groups: { id: string; title: string }[]
    group_evidence: 'not_checked' | 'observed' | 'unavailable'
    groups_truncated: boolean
    observed_sharing?: Sharing | null
    item_type?: string | null
    /** For a bare service address: what the Console's own check of that address found. */
    service_probe?: 'responding' | 'blocked' | 'not_checked' | null
  }[]
  limitations: string[]
  effective_access_tested: boolean
  checked_at: string
  scope: string
}

export interface AccessSubject {
  username: string
  status: 'observed' | 'unavailable' | 'not_checked'
  disabled: boolean | null
  org_id: string | null
  group_count: number | null
  groups_truncated: boolean
  checked_at: string | null
  notes: string[]
}
import type { ItemMetadataCheck } from './item-metadata'
