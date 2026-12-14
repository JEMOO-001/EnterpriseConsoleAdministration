import assert from 'node:assert/strict'
import { test } from 'node:test'
import type {
  InventoryObservation,
  InventoryReport,
  InventoryResource,
} from '../src/api/inventory.ts'
import {
  certificatesView,
  gatewaysView,
  matches,
  sectionState,
  servicesView,
} from '../src/features/jean/servers-inventory.ts'

const NOW = Date.parse('2026-12-14T12:00:00Z')

function check(
  source: string,
  health: InventoryObservation['health'],
  failure: string | null = null,
): InventoryObservation {
  return {
    source,
    checked_at: '2026-12-14T11:00:00Z',
    duration_ms: 12,
    health,
    availability: health === 'unknown' ? 'unavailable' : 'observed',
    http_status: null,
    arcgis_code: null,
    failure,
    message: 'Synthetic check.',
  }
}

function resource(
  category: InventoryResource['category'],
  name: string,
  facts: Record<string, string>,
  observations: InventoryObservation[] = [],
): InventoryResource {
  return { key: `${category}:${name}`, category, name, target: 'hosting', facts, observations }
}

function report(
  resources: InventoryResource[],
  catalogs: InventoryReport['catalogs'] = [],
): InventoryReport {
  return {
    id: 'r1',
    actor: 'owner',
    portal_url: 'https://portal.example/portal',
    checked_at: '2026-12-14T11:00:00Z',
    duration_ms: 100,
    resources,
    catalogs,
    limited: false,
    request_count: 3,
    scope: 'Synthetic',
    limitations: [],
  }
}

function service(name: string, configured: string, runtime: string) {
  return resource('services', name, {
    Type: 'MapServer',
    Folder: 'Root',
    'Configured state': configured,
    'Runtime state': runtime,
  })
}

test('services: stopped first, then unreported, then intentionally stopped, then running', () => {
  const rows = servicesView(
    report([
      service('Zoning', 'STARTED', 'STARTED'),
      service('Archive', 'STOPPED', 'STOPPED'),
      service('Parcels', 'STARTED', 'STOPPED'),
      service('Roads', 'Unknown', 'Unknown'),
    ]),
  )
  assert.deepEqual(
    rows.map((row) => [row.name, row.word, row.tone]),
    [
      ['Parcels', 'Stopped', 'bad'],
      ['Roads', 'Not reported', 'warn'],
      ['Archive', 'Stopped on purpose', ''],
      ['Zoning', 'Running', 'ok'],
    ],
  )
})

test('section state separates never checked, not configured, empty and ready', () => {
  assert.equal(sectionState(null, 'services'), 'not_collected')
  assert.equal(sectionState(report([]), 'gateways'), 'not_configured')
  const unconfigured = check('serveradmin/services', 'unknown')
  unconfigured.availability = 'not_configured'
  assert.equal(
    sectionState(
      report(
        [],
        [
          {
            category: 'services',
            target: 'x',
            complete: false,
            count: 0,
            observation: unconfigured,
          },
        ],
      ),
      'services',
    ),
    'not_configured',
  )
  assert.equal(
    sectionState(
      report(
        [],
        [
          {
            category: 'services',
            target: 'x',
            complete: true,
            count: 0,
            observation: check('s', 'healthy'),
          },
        ],
      ),
      'services',
    ),
    'empty',
  )
  assert.equal(sectionState(report([service('A', 'STARTED', 'STARTED')]), 'services'), 'ready')
})

test('certificates: soonest first, stored warnings kept, dates passed since the check read Expired', () => {
  const rows = certificatesView(
    report([
      resource('certificates', 'later', { 'Valid until': '2027-06-01T00:00:00+00:00' }, [
        check('c', 'healthy'),
      ]),
      resource('certificates', 'soon', { 'Valid until': '2026-12-24T12:00:00+00:00' }, [
        check('c', 'degraded', 'CERTIFICATE_EXPIRY_WARNING'),
      ]),
      resource('certificates', 'lapsed', { 'Valid until': '2026-12-13T00:00:00+00:00' }, [
        check('c', 'healthy'),
      ]),
      resource('certificates', 'nodates', { 'Valid until': 'Unknown' }, [
        check('c', 'unknown', 'CERTIFICATE_CATALOGUE_DATES_UNAVAILABLE'),
      ]),
    ]),
    NOW,
  )
  assert.deepEqual(
    rows.map((row) => [row.name, row.word, row.daysLeft]),
    [
      ['lapsed', 'Expired', -2],
      ['soon', 'Soon', 10],
      ['later', 'Fine', 168],
      ['nodates', 'Not reported', null],
    ],
  )
})

test('certificates include the one each gateway presented', () => {
  const rows = certificatesView(
    report([
      resource('gateways', 'Portal gateway', { 'TLS valid until': '2027-03-01T00:00:00+00:00' }, [
        check('network/configured-gateway/tls-certificate', 'healthy'),
      ]),
    ]),
    NOW,
  )
  assert.equal(rows.length, 1)
  assert.equal(rows[0].source, 'gateway')
  assert.equal(rows[0].word, 'Fine')
})

test('gateways: unreached DNS stays unknown, never "not working"', () => {
  const [row] = gatewaysView(
    report([
      resource('gateways', 'Portal gateway', { 'Configured base': 'https://gw.example/portal' }, [
        check('network/configured-gateway/dns', 'unknown', 'DNS_UNAVAILABLE'),
      ]),
    ]),
  )
  assert.equal(row.word, 'Unknown')
  assert.equal(row.base, 'https://gw.example/portal')
  assert.deepEqual(
    row.checks.map((c) => c.word),
    ['Not established', 'Not checked', 'Not checked'],
  )
})

test('gateways: all three checks fine reads Fine with the TLS protocol', () => {
  const [row] = gatewaysView(
    report([
      resource('gateways', 'Portal gateway', { 'TLS protocol': 'TLSv1.3' }, [
        check('network/configured-gateway/dns', 'healthy'),
        check('network/configured-gateway/tls', 'healthy'),
        check('network/configured-gateway/tls-certificate', 'healthy'),
      ]),
    ]),
  )
  assert.equal(row.word, 'Fine')
  assert.deepEqual(
    row.checks.map((c) => c.word),
    ['Yes', 'Yes · TLSv1.3', 'Valid 30+ days'],
  )
})

test('search matches every typed word in any field', () => {
  assert.equal(matches('parcel map', 'Parcels', 'MapServer'), true)
  assert.equal(matches('parcel feature', 'Parcels', 'MapServer'), false)
  assert.equal(matches('  ', 'anything'), true)
})
