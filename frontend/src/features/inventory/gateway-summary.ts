import type { InventoryObservation, InventoryResource } from '../../api/inventory'
import type { HealthStatus } from '../../api/types'

const REQUIRED = [
  'network/configured-gateway/dns',
  'network/configured-gateway/tls',
  'network/configured-gateway/tls-certificate',
]
// Failed resolution or connection: the check could not establish reachability.
const UNREACHED = new Set(['DNS_UNAVAILABLE', 'CONNECTION_UNAVAILABLE'])

export const LEGACY_DOWN_NOTE =
  'An earlier check recorded a failed resolution or connection as Down. Reachability remains unknown; any separate TLS or certificate findings still apply. The checks below keep their recorded values.'

export interface ResourceSummary {
  health: HealthStatus
  note: string | null
}

// Healthy only when each required gateway check is present once and healthy. Missing, partial or
// duplicate evidence stays Unknown; recorded degraded TLS or expiry evidence is kept.
function gatewaySummary(observations: InventoryObservation[]): ResourceSummary {
  const checks = observations.filter((o) => REQUIRED.includes(o.source))
  const legacy = checks.some((o) => o.health === 'down' && UNREACHED.has(o.failure ?? ''))
  const health = checks.map((o) => (UNREACHED.has(o.failure ?? '') ? 'unknown' : o.health))
  const complete = REQUIRED.every((source) => {
    const found = checks.filter((o) => o.source === source)
    return (
      found.length === 1 &&
      found[0].health === 'healthy' &&
      found[0].availability === 'observed' &&
      found[0].failure === null
    )
  })
  return {
    health: health.includes('down')
      ? 'down'
      : health.includes('degraded')
        ? 'degraded'
        : complete
          ? 'healthy'
          : 'unknown',
    note: legacy ? LEGACY_DOWN_NOTE : null,
  }
}

export function resourceSummary(resource: InventoryResource): ResourceSummary {
  if (resource.category === 'gateways') return gatewaySummary(resource.observations)
  const primary =
    resource.observations.find((o) => o.health === 'down') ??
    resource.observations.find((o) => o.health === 'degraded') ??
    resource.observations.find((o) => o.health === 'healthy') ??
    resource.observations[0]
  return { health: primary?.health ?? 'unknown', note: null }
}
