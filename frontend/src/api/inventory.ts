import type { HealthStatus } from './types'
import { readPortal } from './session-read.ts'

export type InventoryCategory =
  | 'servers'
  | 'services'
  | 'data_stores'
  | 'machines'
  | 'certificates'
  | 'gateways'
  | 'indexes'
  | 'licenses'
  | 'federation_validation'
export interface InventoryObservation {
  source: string
  checked_at: string
  duration_ms: number | null
  health: HealthStatus
  availability: 'observed' | 'unavailable' | 'not_configured' | 'limited'
  http_status: number | null
  arcgis_code: number | null
  failure: string | null
  message: string
}
export interface InventoryResource {
  key: string
  category: InventoryCategory
  name: string
  target: string
  facts: Record<string, string>
  observations: InventoryObservation[]
}
export interface InventoryCatalog {
  category: InventoryCategory
  target: string
  complete: boolean
  count: number
  observation: InventoryObservation
}
export interface InventoryReport {
  id: string | null
  actor: string
  portal_url: string
  checked_at: string
  duration_ms: number
  resources: InventoryResource[]
  catalogs: InventoryCatalog[]
  limited: boolean
  request_count: number
  scope: string
  limitations: string[]
}
export const inventoryApi = {
  collectorStatus: (signal: AbortSignal) =>
    readPortal<{ available: boolean; message: string }>('/api/inventory/collector-status', signal),
  latest: (signal: AbortSignal) =>
    readPortal<InventoryReport | null>('/api/inventory/latest', signal),
  inspect: (signal: AbortSignal) => readPortal<InventoryReport>('/api/inventory', signal),
}
