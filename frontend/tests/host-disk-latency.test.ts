import assert from 'node:assert/strict'
import { test } from 'node:test'
import {
  diskLatencyVolumes,
  latencyText,
  operationCount,
  verifyHostDiskLatency,
  windowText,
  type DiskLatencyVolume,
} from '../src/api/host-disk-latency.ts'
import type { HostMetrics } from '../src/api/hosts.ts'
import type { NetworkInterface } from '../src/api/host-network.ts'

const EXACT = '9007199254740993'
const INVALID = /could not be verified/i
const refuse = (): never => {
  throw new Error('Disk latency evidence could not be verified.')
}
const messages = {
  source_unavailable: 'The configured source could not be read.',
  first_disk_latency_sample: 'Disk latency needs a second valid sample of the same volume.',
  no_completed_reads:
    'No read operations completed in the observed window; read latency is unknown.',
  no_completed_writes:
    'No write operations completed in the observed window; write latency is unknown.',
  volume_identity_changed:
    "The configured volume's native identity changed; latency continuity is not claimed.",
}
const issue = (code: keyof typeof messages) => ({ code, message: messages[code] })
const nulls = {
  window_seconds: null,
  completed_reads: null,
  completed_writes: null,
  read_latency_ms: null,
  write_latency_ms: null,
}

function complete(resource_id = 'resource-0e000001'): Record<string, unknown> {
  return {
    resource_id,
    completeness: 'complete',
    issues: [],
    window_seconds: 2.5,
    completed_reads: EXACT,
    completed_writes: '3',
    read_latency_ms: 2.5,
    write_latency_ms: 0,
    unit: 'milliseconds',
    latency_semantics: 'native_counter_delta_mean',
  }
}

function idleWrites(resource_id = 'resource-0e000002'): Record<string, unknown> {
  return {
    ...complete(resource_id),
    completeness: 'partial',
    issues: [issue('no_completed_writes')],
    completed_writes: '0',
    write_latency_ms: null,
  }
}

function baseline(code: keyof typeof messages, completeness = 'partial'): Record<string, unknown> {
  return { ...complete('resource-0e000003'), ...nulls, completeness, issues: [issue(code)] }
}

test('exact counts, measured zero, tiny positive means and unknown stay distinct in parsing and display', () => {
  const [first, second] = diskLatencyVolumes(
    [complete(), { ...idleWrites(), read_latency_ms: 1e-7 }],
    refuse,
  )
  assert.equal(first.completed_reads, EXACT)
  assert.equal(operationCount(first.completed_reads), '9,007,199,254,740,993')
  assert.equal(latencyText(first.read_latency_ms), '2.5 ms')
  assert.equal(latencyText(first.write_latency_ms), '0 ms')
  assert.equal(second.read_latency_ms, 1e-7)
  assert.equal(latencyText(second.read_latency_ms), 'Less than 0.001 ms (positive)')
  assert.equal(latencyText(0.0004), 'Less than 0.001 ms (positive)')
  assert.notEqual(latencyText(0.0015), '0 ms')
  assert.equal(latencyText(second.write_latency_ms), 'Unknown')
  assert.equal(operationCount(second.completed_writes), '0')
  assert.equal(operationCount(null), 'Unknown')
  assert.equal(windowText(first.window_seconds), '2.5 s')
  assert.equal(windowText(null), 'Not reported')
})

test('absent latency evidence from legacy or disabled payloads is unreported and empty, never zero', () => {
  assert.deepEqual(diskLatencyVolumes(undefined, refuse), [])
})

test('each closed state parses with only allowlisted fields and fixed issue messages', () => {
  const hostile = {
    ...baseline('first_disk_latency_sample'),
    volume_name: 'PRIVATE-VOLUME',
    drive: 'D:',
    issues: [{ ...issue('first_disk_latency_sample'), detail: 'PRIVATE' }],
  }
  const parsed = diskLatencyVolumes(
    [
      hostile,
      { ...baseline('source_unavailable', 'unavailable'), resource_id: 'resource-0e000004' },
      { ...baseline('volume_identity_changed', 'unavailable'), resource_id: 'resource-0e000005' },
      { ...baseline('volume_identity_changed'), resource_id: 'resource-0e000006' },
      {
        ...idleWrites('resource-0e000007'),
        completed_reads: '0',
        read_latency_ms: null,
        issues: [issue('no_completed_reads'), issue('no_completed_writes')],
      },
    ],
    refuse,
  )
  assert.equal(parsed.length, 5)
  assert.equal(Object.hasOwn(parsed[0], 'volume_name'), false)
  assert.equal(Object.hasOwn(parsed[0], 'drive'), false)
  assert.equal(Object.hasOwn(parsed[0].issues[0], 'detail'), false)
  assert.equal(JSON.stringify(parsed).includes('PRIVATE'), false)
  assert.equal(JSON.stringify(parsed).includes('D:'), false)
})

test('contradictory, malformed, oversized or duplicate latency evidence is refused', () => {
  const candidates: unknown[] = [
    null,
    {},
    'resource-0e000001',
    [null],
    [{ ...complete(), completed_reads: Number(EXACT) }],
    [{ ...complete(), completed_reads: '18446744073709551616' }],
    [{ ...complete(), completed_reads: '01' }],
    [{ ...complete(), completed_reads: '-1' }],
    [{ ...complete(), completed_reads: '0' }],
    [{ ...complete(), read_latency_ms: null }],
    [{ ...complete(), read_latency_ms: true }],
    [{ ...complete(), read_latency_ms: -1 }],
    [{ ...complete(), read_latency_ms: 3_600_001 }],
    [{ ...complete(), read_latency_ms: '2.5' }],
    [{ ...complete(), window_seconds: 0.5 }],
    [{ ...complete(), window_seconds: null }],
    [{ ...complete(), window_seconds: 3601 }],
    [{ ...complete(), issues: [issue('source_unavailable')] }],
    [{ ...complete(), unit: 'seconds' }],
    [{ ...complete(), latency_semantics: 'mean_of_all_io' }],
    [{ ...complete(), resource_id: 'D:' }],
    [{ ...idleWrites(), issues: [] }],
    [{ ...idleWrites(), write_latency_ms: 0 }],
    [{ ...idleWrites(), issues: [issue('no_completed_reads')] }],
    [{ ...idleWrites(), issues: [issue('no_completed_writes'), issue('source_unavailable')] }],
    [{ ...idleWrites(), completeness: 'complete' }],
    [{ ...baseline('first_disk_latency_sample'), completeness: 'unavailable' }],
    [{ ...baseline('source_unavailable', 'unavailable'), completeness: 'partial' }],
    [{ ...baseline('first_disk_latency_sample'), completed_reads: '0' }],
    [{ ...baseline('first_disk_latency_sample'), issues: [] }],
    [
      {
        ...baseline('first_disk_latency_sample'),
        issues: [issue('first_disk_latency_sample'), issue('volume_identity_changed')],
      },
    ],
    [{ ...baseline('no_completed_reads') }],
    [
      {
        ...baseline('source_unavailable', 'unavailable'),
        issues: [{ code: 'source_unavailable', message: 'PRIVATE' }],
      },
    ],
    [
      {
        ...baseline('source_unavailable', 'unavailable'),
        issues: [{ code: 'private_code', message: 'PRIVATE' }],
      },
    ],
    [{ ...baseline('source_unavailable', 'unavailable'), completeness: 'complete' }],
    [complete(), complete()],
    Array.from({ length: 9 }, (_, index) => complete(`resource-0e00001${index}`)),
  ]
  for (const candidate of candidates) assert.throws(() => diskLatencyVolumes(candidate, refuse))
})

test('counts and aliases require the whole string, refusing line terminators and padding', () => {
  for (const terminator of ['\n', '\r\n', '\r', ' ', ' ', ' ', '\u0085', '\t']) {
    for (const value of [`1${terminator}`, `${terminator}1`]) {
      assert.throws(() => diskLatencyVolumes([{ ...complete(), completed_writes: value }], refuse))
    }
    assert.throws(() =>
      diskLatencyVolumes(
        [{ ...complete(), resource_id: `resource-0e000001${terminator}` }],
        refuse,
      ),
    )
  }
})

function host(latency: unknown, network: unknown[] = []): HostMetrics {
  return {
    source_ref: 'agent-a',
    checked_at: '2026-10-20T10:00:00Z',
    sampled_at: '2026-10-20T10:00:00Z',
    availability: 'partial',
    complete: false,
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
        disks: [
          {
            resource_id: 'resource-0b000001',
            completeness: 'complete',
            issues: [],
            total_bytes: 2,
            free_bytes: 1,
            used_bytes: 1,
          },
        ],
        network: network as NetworkInterface[],
        disk_latency: latency as DiskLatencyVolume[],
      },
      iis: null,
    },
  }
}

test('live and saved host results verify latency without altering other values', () => {
  const verified = verifyHostDiskLatency(host([complete(), idleWrites()]))
  assert.equal(verified.telemetry?.windows?.disk_latency.length, 2)
  assert.equal(verified.telemetry?.windows?.disk_latency[0].completed_reads, EXACT)
  assert.equal(verified.telemetry?.windows?.cpu.utilization_percent, 1)
  const legacy = host(undefined)
  Reflect.deleteProperty(legacy.telemetry!.windows!, 'disk_latency')
  assert.deepEqual(verifyHostDiskLatency(legacy).telemetry?.windows?.disk_latency, [])
  assert.throws(() => verifyHostDiskLatency(host([{ ...complete(), completed_reads: 1 }])), INVALID)
  // Latency aliases are a separate namespace from disk and network aliases.
  assert.throws(() => verifyHostDiskLatency(host([complete('resource-0b000001')])), INVALID)
  assert.throws(
    () => verifyHostDiskLatency(host([complete()], [{ resource_id: 'resource-0e000001' }])),
    INVALID,
  )
  const disabled = { ...host([]), telemetry: { checked_at: 'x', windows: null, iis: null } }
  assert.equal(verifyHostDiskLatency(disabled), disabled)
})
