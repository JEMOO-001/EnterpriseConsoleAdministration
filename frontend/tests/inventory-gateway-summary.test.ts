import assert from 'node:assert/strict'
import { test } from 'node:test'
import type { InventoryObservation, InventoryResource } from '../src/api/inventory.ts'
import { LEGACY_DOWN_NOTE, resourceSummary } from '../src/features/inventory/gateway-summary.ts'

const DNS = 'network/configured-gateway/dns'
const TLS = 'network/configured-gateway/tls'
const CERTIFICATE = 'network/configured-gateway/tls-certificate'

function check(
  source: string,
  health: InventoryObservation['health'],
  failure: string | null = null,
): InventoryObservation {
  return {
    source,
    checked_at: '2026-10-22T12:00:00Z',
    duration_ms: null,
    health,
    availability: health === 'unknown' ? 'unavailable' : 'observed',
    http_status: null,
    arcgis_code: null,
    failure,
    message: 'Synthetic check.',
  }
}

function resource(
  observations: InventoryObservation[],
  category: InventoryResource['category'] = 'gateways',
): InventoryResource {
  return {
    key: `${category}:edge`,
    category,
    name: 'Edge',
    target: 'edge',
    facts: {},
    observations,
  }
}

const healthy = [check(DNS, 'healthy'), check(TLS, 'healthy'), check(CERTIFICATE, 'healthy')]

test('a gateway is healthy only with each required check present once and healthy', () => {
  assert.deepEqual(resourceSummary(resource(healthy)), { health: 'healthy', note: null })
  const cases: InventoryObservation[][] = [
    [check(DNS, 'healthy')],
    [check(DNS, 'healthy'), check(TLS, 'healthy')],
    [
      check(DNS, 'healthy'),
      check(TLS, 'unknown', 'TLS_UNAVAILABLE'),
      check(CERTIFICATE, 'unknown'),
    ],
    [
      check(DNS, 'healthy'),
      check(TLS, 'healthy'),
      check(CERTIFICATE, 'unknown', 'CERTIFICATE_DATES_UNAVAILABLE'),
    ],
    [...healthy, check(TLS, 'healthy')],
    [...healthy, check(TLS, 'unknown', 'TLS_ADMISSION_TIMEOUT')],
    healthy.map((o) => (o.source === TLS ? { ...o, availability: 'unavailable' } : o)),
    healthy.map((o) =>
      o.source === CERTIFICATE ? { ...o, failure: 'CERTIFICATE_DATES_UNAVAILABLE' } : o,
    ),
    [check(DNS, 'unknown', 'DNS_ADMISSION_TIMEOUT')],
    [],
  ]
  for (const observations of cases)
    assert.equal(
      resourceSummary(resource(observations)).health,
      'unknown',
      JSON.stringify(observations),
    )
})

test('unrelated observations never make a gateway green or hide its required evidence', () => {
  const unrelated = check('inventory/gateways', 'healthy')
  assert.equal(resourceSummary(resource([check(DNS, 'healthy'), unrelated])).health, 'unknown')
  assert.equal(resourceSummary(resource([...healthy, check('other', 'down')])).health, 'healthy')
})

test('known negative TLS and expiry evidence is kept without inventing a cause', () => {
  for (const failure of ['TLS_CERTIFICATE_REJECTED', 'TLS_HANDSHAKE_FAILED', 'TLS_UNAVAILABLE']) {
    const observations = [
      check(DNS, 'healthy'),
      check(TLS, 'degraded', failure),
      check(CERTIFICATE, 'unknown'),
    ]
    assert.deepEqual(resourceSummary(resource(observations)), { health: 'degraded', note: null })
  }
  const expiring = [
    check(DNS, 'healthy'),
    check(TLS, 'healthy'),
    check(CERTIFICATE, 'degraded', 'CERTIFICATE_EXPIRY_CRITICAL'),
  ]
  assert.equal(resourceSummary(resource(expiring)).health, 'degraded')
})

test('legacy Down for a failed resolution or connection reads as Unknown with an explanation', () => {
  const dns = resourceSummary(resource([check(DNS, 'down', 'DNS_UNAVAILABLE')]))
  assert.deepEqual(dns, { health: 'unknown', note: LEGACY_DOWN_NOTE })
  const connection = resourceSummary(
    resource([check(DNS, 'healthy'), check(TLS, 'down', 'CONNECTION_UNAVAILABLE')]),
  )
  assert.deepEqual(connection, { health: 'unknown', note: LEGACY_DOWN_NOTE })
  // A historical reachability failure does not hide a separately recorded TLS warning.
  assert.deepEqual(
    resourceSummary(
      resource([
        check(DNS, 'down', 'DNS_UNAVAILABLE'),
        check(TLS, 'degraded', 'TLS_CERTIFICATE_REJECTED'),
      ]),
    ),
    { health: 'degraded', note: LEGACY_DOWN_NOTE },
  )
  // Current rows record the same failures as Unknown and need no explanation.
  assert.deepEqual(resourceSummary(resource([check(DNS, 'unknown', 'DNS_UNAVAILABLE')])), {
    health: 'unknown',
    note: null,
  })
  // A legacy verified TLS row without the certificate check is not green.
  assert.equal(
    resourceSummary(resource([check(DNS, 'healthy'), check(TLS, 'healthy')])).health,
    'unknown',
  )
})

test('other categories keep their existing worst-observed selection', () => {
  const machine = (observations: InventoryObservation[]) =>
    resourceSummary(resource(observations, 'machines'))
  assert.deepEqual(machine([check('a', 'unknown'), check('b', 'healthy')]), {
    health: 'healthy',
    note: null,
  })
  assert.equal(
    machine([check('a', 'healthy'), check('b', 'degraded'), check('c', 'down', 'DNS_UNAVAILABLE')])
      .health,
    'down',
  )
  assert.equal(machine([check('a', 'unknown')]).health, 'unknown')
  assert.equal(machine([]).health, 'unknown')
  assert.equal(
    resourceSummary(resource([check(DNS, 'down', 'DNS_UNAVAILABLE')], 'certificates')).health,
    'down',
  )
})
