import assert from 'node:assert/strict'
import { test } from 'node:test'
import {
  networkCounter,
  networkInterfaces,
  verifyHostNetwork,
  type NetworkInterface,
} from '../src/api/host-network.ts'
import type { HostMetrics } from '../src/api/hosts.ts'

const MAX = '18446744073709551615'
const INVALID = /could not be verified/i
const refuse = (): never => {
  throw new Error('Network evidence could not be verified.')
}

function complete(resource_id = 'resource-0c000001'): Record<string, unknown> {
  return {
    resource_id,
    completeness: 'complete',
    issues: [],
    received_bytes: MAX,
    sent_bytes: '0',
    receive_error_packets: '0',
    transmit_error_packets: '3',
    receive_discard_packets: '9007199254740993',
    transmit_discard_packets: '0',
    counter_semantics: 'native_cumulative_counter',
  }
}

function unavailable(resource_id = 'resource-0c000002'): Record<string, unknown> {
  return {
    ...complete(resource_id),
    completeness: 'unavailable',
    issues: [{ code: 'source_unavailable', message: 'The configured source could not be read.' }],
    received_bytes: null,
    sent_bytes: null,
    receive_error_packets: null,
    transmit_error_packets: null,
    receive_discard_packets: null,
    transmit_discard_packets: null,
  }
}

test('exact unsigned 64-bit text and measured zero stay exact through parsing and display', () => {
  const [first] = networkInterfaces([complete()], refuse)
  assert.equal(first.received_bytes, MAX)
  assert.equal(networkCounter(first.received_bytes), '18,446,744,073,709,551,615')
  assert.equal(networkCounter(first.receive_discard_packets), '9,007,199,254,740,993')
  assert.equal(networkCounter(first.sent_bytes), '0')
  assert.equal(networkCounter(null), 'Unknown')
})

test('absent network evidence from legacy payloads is unknown and empty, never zero', () => {
  assert.deepEqual(networkInterfaces(undefined, refuse), [])
})

test('only allowlisted fields are copied and issue messages come from fixed codes', () => {
  const hostile = {
    ...unavailable(),
    alias: 'PRIVATE-NIC',
    interface_guid: 'PRIVATE-GUID',
    issues: [
      {
        code: 'source_unavailable',
        message: 'The configured source could not be read.',
        detail: 'PRIVATE',
      },
    ],
  }
  const [parsed] = networkInterfaces([hostile], refuse)
  assert.equal(Object.hasOwn(parsed, 'alias'), false)
  assert.equal(Object.hasOwn(parsed, 'interface_guid'), false)
  assert.equal(Object.hasOwn(parsed.issues[0], 'detail'), false)
  assert.equal(JSON.stringify(parsed).includes('PRIVATE'), false)
  assert.equal(parsed.completeness, 'unavailable')
  assert.equal(parsed.received_bytes, null)
})

test('malformed, inconsistent, oversized or duplicate network evidence is refused', () => {
  const candidates: unknown[] = [
    null,
    {},
    'resource-0c000001',
    [null],
    [{ ...complete(), received_bytes: Number.MAX_SAFE_INTEGER }],
    [{ ...complete(), received_bytes: '18446744073709551616' }],
    [{ ...complete(), received_bytes: '01' }],
    [{ ...complete(), received_bytes: '-1' }],
    [{ ...complete(), received_bytes: ' 1' }],
    [{ ...complete(), received_bytes: '1e3' }],
    [{ ...complete(), sent_bytes: null }],
    [{ ...complete(), issues: unavailable().issues }],
    [{ ...unavailable(), received_bytes: '0' }],
    [{ ...unavailable(), issues: [] }],
    [{ ...unavailable(), completeness: 'partial' }],
    [{ ...unavailable(), issues: [{ code: 'source_unavailable', message: 'PRIVATE' }] }],
    [{ ...unavailable(), issues: [{ code: 'private_code', message: 'PRIVATE' }] }],
    [{ ...complete(), counter_semantics: 'cumulative_since_interface_start' }],
    [{ ...complete(), resource_id: 'Ethernet 0' }],
    [complete(), complete()],
    Array.from({ length: 9 }, (_, index) => complete(`resource-0c00001${index}`)),
  ]
  for (const candidate of candidates) assert.throws(() => networkInterfaces(candidate, refuse))
})

test('counters and aliases require the whole string, refusing line terminators and padding', () => {
  const terminators = ['\n', '\r\n', '\r', ' ', ' ', '\u0085', ' ', '\t', ' ']
  for (const terminator of terminators) {
    for (const value of [`1${terminator}`, `${terminator}1`, `${MAX}${terminator}`]) {
      assert.throws(() => networkInterfaces([{ ...complete(), received_bytes: value }], refuse))
    }
    for (const alias of [`resource-0c000001${terminator}`, `${terminator}resource-0c000001`]) {
      assert.throws(() => networkInterfaces([{ ...complete(), resource_id: alias }], refuse))
    }
  }
  const [exact] = networkInterfaces([complete()], refuse)
  assert.equal(exact.received_bytes, MAX)
  assert.equal(exact.sent_bytes, '0')
  assert.equal(exact.resource_id, 'resource-0c000001')
})

function host(network: unknown): HostMetrics {
  return {
    source_ref: 'agent-a',
    checked_at: '2026-10-20T10:00:00Z',
    sampled_at: '2026-10-20T10:00:00Z',
    availability: 'available',
    complete: true,
    failure: null,
    message: 'Synthetic.',
    provenance: 'configured_authenticated_read_only_agent',
    scope: 'local_windows_metrics_and_explicit_iis_files',
    interpretation: [],
    telemetry: {
      checked_at: '2026-10-20T10:00:00Z',
      windows: {
        checked_at: '2026-10-20T10:00:00Z',
        cpu: { completeness: 'complete', issues: [], utilization_percent: 1, window_seconds: 1 },
        memory: {
          completeness: 'complete',
          issues: [],
          total_bytes: 1,
          available_bytes: 1,
          used_bytes: 0,
        },
        disks: [],
        network: network as NetworkInterface[],
      },
      iis: null,
    },
  }
}

test('live and saved host results verify network evidence without altering other values', () => {
  const verified = verifyHostNetwork(host([complete(), unavailable()]))
  assert.equal(verified.telemetry?.windows?.network.length, 2)
  assert.equal(verified.telemetry?.windows?.network[0].received_bytes, MAX)
  assert.equal(verified.telemetry?.windows?.cpu.utilization_percent, 1)
  const withoutNetwork = host(undefined)
  Reflect.deleteProperty(withoutNetwork.telemetry!.windows!, 'network')
  assert.deepEqual(verifyHostNetwork(withoutNetwork).telemetry?.windows?.network, [])
  assert.throws(() => verifyHostNetwork(host([{ ...complete(), received_bytes: 1 }])), INVALID)
  const disabled = { ...host([]), telemetry: { checked_at: 'x', windows: null, iis: null } }
  assert.equal(verifyHostNetwork(disabled), disabled)
})
