import assert from 'node:assert/strict'
import { test, type TestContext } from 'node:test'
import {
  iisPools,
  poolEvidenceText,
  poolRecycleText,
  poolStateText,
  verifyHostIisPools,
} from '../src/api/host-iis-pools.ts'
import { hostApi, type HostMetrics } from '../src/api/hosts.ts'
import { readSavedMetrics } from '../src/api/metric-collections.ts'
import { metricHistoryApi } from '../src/api/metric-history.ts'

const INVALID = /could not be verified/i
const refuse = (): never => {
  throw new Error('IIS application pool evidence could not be verified.')
}
const SAMPLE = '2026-10-21T08:00:00Z'
const messages = {
  source_unavailable: 'The configured source could not be read.',
  iis_pool_not_reported:
    'The counter provider did not report this configured application pool at this read; its existence and state are not inferred.',
  iis_pool_instance_ambiguous:
    'A second provider instance with this configured pool name was reported; both values are withheld.',
  iis_pool_ambiguity_unverified:
    'A second provider instance with this configured pool name could not be ruled out; this value is withheld.',
  iis_pool_state_unrecognized:
    'The native application pool state code is outside the accepted fixed mapping; the state is unknown.',
}
type Code = keyof typeof messages

function state(value: string | Code): Record<string, unknown> {
  return value in messages
    ? {
        completeness: 'unavailable',
        issues: [{ code: value, message: messages[value as Code] }],
        state: 'unknown',
      }
    : { completeness: 'complete', issues: [], state: value }
}

function recycles(value: number | Code): Record<string, unknown> {
  return typeof value === 'number'
    ? { completeness: 'complete', issues: [], recycles: value }
    : {
        completeness: 'unavailable',
        issues: [{ code: value, message: messages[value] }],
        recycles: null,
      }
}

function pool(
  index: number,
  stateValue: string | Code = 'running',
  recycleValue: number | Code = 0,
): Record<string, unknown> {
  const known = [stateValue in messages, typeof recycleValue !== 'number'].filter((x) => !x).length
  return {
    completeness: known === 2 ? 'complete' : known === 0 ? 'unavailable' : 'partial',
    issues: [],
    resource_id: `resource-0a00000${index}`,
    label: `Gateway pool ${index}`,
    state: state(stateValue),
    recycles: recycles(recycleValue),
    count_semantics: 'native_point_observation',
    selection_semantics: 'configured_named_counters_with_duplicate_probe',
  }
}

function report(pools: Record<string, unknown>[] = [pool(1)], checkedAt = SAMPLE) {
  return { checked_at: checkedAt, pools, scope: 'agent_host_local_app_pool_was_counters' }
}

test('known, partial and withheld pools keep their facts and recomputed completeness', () => {
  const parsed = iisPools(
    report([
      pool(1, 'running', 0),
      pool(2, 'iis_pool_state_unrecognized', 7),
      pool(3, 'iis_pool_instance_ambiguous', 'iis_pool_instance_ambiguous'),
      pool(4, 'disabled', 'iis_pool_ambiguity_unverified'),
    ]),
    refuse,
  )
  assert.deepEqual(
    parsed?.pools.map((item) => [item.completeness, item.state.state, item.recycles.recycles]),
    [
      ['complete', 'running', 0],
      ['partial', 'unknown', 7],
      ['unavailable', 'unknown', null],
      ['partial', 'disabled', null],
    ],
  )
})

test('absent or null pool evidence is unreported, never stopped or zero', () => {
  assert.equal(iisPools(undefined, refuse), null)
  assert.equal(iisPools(null, refuse), null)
})

test('malformed, contradictory, disclosing or one-sided evidence is refused', () => {
  const base = report()
  const first = pool(1)
  const invalid: unknown[] = [
    { ...base, pools: [] },
    { ...base, pools: Array.from({ length: 9 }, (_, index) => pool(index)) },
    { ...base, pools: [first, { ...pool(2), resource_id: first.resource_id }] },
    { ...base, pools: [first, { ...pool(2), label: first.label }] },
    { ...base, scope: 'whole_host' },
    { ...base, checked_at: 'yesterday' },
    { ...base, pools: [{ ...first, completeness: 'partial' }] },
    {
      ...base,
      pools: [
        {
          ...first,
          issues: [{ code: 'source_unavailable', message: messages.source_unavailable }],
        },
      ],
    },
    { ...base, pools: [{ ...first, resource_id: 'DefaultAppPool' }] },
    { ...base, pools: [{ ...first, label: '' }] },
    { ...base, pools: [{ ...first, label: ' Gateway' }] },
    { ...base, pools: [{ ...first, label: 'Gate\nway' }] },
    { ...base, pools: [{ ...first, label: 'Gate‮way' }] },
    { ...base, pools: [{ ...first, label: 'x'.repeat(65) }] },
    { ...base, pools: [{ ...first, label: 7 }] },
    {
      ...base,
      pools: [{ ...first, selection_semantics: 'configured_name_single_instance_checked' }],
    },
    { ...base, pools: [{ ...first, count_semantics: 'rate' }] },
    { ...base, pools: [{ ...first, state: { ...state('running'), state: 'stopped' } }] },
    { ...base, pools: [{ ...first, state: { ...state('running'), state: true } }] },
    { ...base, pools: [{ ...first, recycles: { ...recycles(0), recycles: true } }] },
    { ...base, pools: [{ ...first, recycles: { ...recycles(0), recycles: '0' } }] },
    { ...base, pools: [{ ...first, recycles: { ...recycles(0), recycles: 1.5 } }] },
    { ...base, pools: [{ ...first, recycles: { ...recycles(0), recycles: -1 } }] },
    { ...base, pools: [{ ...first, recycles: { ...recycles(0), recycles: 2 ** 32 } }] },
    {
      ...base,
      pools: [
        {
          ...first,
          state: {
            ...state('running'),
            issues: [{ code: 'source_unavailable', message: messages.source_unavailable }],
          },
        },
      ],
    },
    {
      ...base,
      pools: [
        { ...pool(1, 'source_unavailable'), state: { ...state('source_unavailable'), issues: [] } },
      ],
    },
    {
      ...base,
      pools: [
        {
          ...pool(1, 'source_unavailable'),
          state: {
            ...state('source_unavailable'),
            issues: [{ code: 'source_unavailable', message: 'altered' }],
          },
        },
      ],
    },
    { ...base, pools: [{ ...pool(1, 0 as never, 'iis_pool_state_unrecognized') }] },
    { ...base, pools: [pool(1, 'iis_pool_instance_ambiguous', 0)] },
    { ...base, pools: { 0: first } },
    [base],
    'running',
  ]
  for (const value of invalid) assert.throws(() => iisPools(value, refuse), INVALID)
})

test('only allowlisted fields are copied and texts stay neutral', () => {
  const parsed = iisPools(
    {
      ...report([{ ...pool(1, 'running', 0), pool: 'PrivatePool', path: '\\APP_POOL_WAS(x)' }]),
      host: 'x',
    },
    refuse,
  )
  assert.deepEqual(Object.keys(parsed ?? {}).sort(), ['checked_at', 'pools', 'scope'])
  const [item] = parsed?.pools ?? []
  assert.deepEqual(Object.keys(item).sort(), [
    'completeness',
    'count_semantics',
    'issues',
    'label',
    'recycles',
    'resource_id',
    'selection_semantics',
    'state',
  ])
  assert.equal(poolStateText(item.state), 'Running')
  assert.equal(poolRecycleText(item.recycles), '0')
  assert.equal(poolEvidenceText(item), 'Both values reported')
  const unknown = iisPools(
    report([
      pool(1, 'iis_pool_not_reported', 'iis_pool_ambiguity_unverified'),
      pool(2, 'iis_pool_state_unrecognized', 4),
      pool(3, 'iis_pool_instance_ambiguous', 'iis_pool_instance_ambiguous'),
    ]),
    refuse,
  )
  const [withheld, partial, ambiguous] = unknown?.pools ?? []
  // Short fixed reason labels; no raw enum, native text or method metadata reaches the operator.
  assert.equal(poolStateText(withheld.state), 'Unknown: pool not reported by the host')
  assert.equal(poolRecycleText(withheld.recycles), 'Unknown: pool match could not be confirmed')
  assert.equal(poolStateText(partial.state), 'Unknown: unrecognized state')
  assert.equal(poolStateText(ambiguous.state), 'Unknown: more than one pool matched this name')
  assert.deepEqual([withheld, partial, ambiguous].map(poolEvidenceText), [
    'Values not verified',
    'Some values unknown',
    'Values not verified',
  ])
  for (const entry of [item, withheld, partial, ambiguous])
    for (const text of [
      poolStateText(entry.state),
      poolRecycleText(entry.recycles),
      poolEvidenceText(entry),
    ])
      assert.doesNotMatch(
        text,
        /healthy|available|stopped|down|failing|iis_pool|complete|partial|unavailable|probe|#1|APP_POOL/i,
      )
})

function hostMetrics(pools: unknown, windows: unknown = null, checkedAt = SAMPLE): HostMetrics {
  const telemetry: Record<string, unknown> = { checked_at: checkedAt, windows, iis: null }
  if (pools !== undefined) telemetry.iis_pools = pools
  return {
    source_ref: 'agent-a',
    checked_at: '2026-10-21T08:00:01Z',
    sampled_at: checkedAt,
    availability: 'partial',
    complete: false,
    failure: null,
    message: 'Synthetic.',
    provenance: 'configured_authenticated_read_only_agent',
    scope: 'local_windows_metrics_and_explicit_iis_files',
    interpretation: [],
    telemetry: telemetry as HostMetrics['telemetry'],
    clock: null,
  }
}

test('live verification accepts pool-only results and refuses mismatched timing or aliases', () => {
  const verified = verifyHostIisPools(hostMetrics(report()))
  assert.equal(verified.telemetry?.iis_pools?.pools[0].state.state, 'running')
  assert.equal(verified.telemetry?.windows, null)
  assert.equal(verifyHostIisPools(hostMetrics(undefined)).telemetry?.iis_pools, null)
  // Beside Windows evidence, the other fields are untouched.
  const windows = { checked_at: SAMPLE, marker: 'cpu', disks: [], network: [], disk_latency: [] }
  assert.deepEqual(verifyHostIisPools(hostMetrics(report(), windows)).telemetry?.windows, windows)
  for (const bad of [
    hostMetrics(report([pool(1)], '2026-10-21T08:00:31Z')),
    hostMetrics(report([pool(1)], '2026-10-21T07:59:29Z')),
    { ...hostMetrics(report()), sampled_at: null },
    { ...hostMetrics(report()), sampled_at: '2026-10-21T07:59:59Z' },
    hostMetrics(report(), { ...windows, disks: [{ resource_id: 'resource-0a000001' }] }),
    hostMetrics({ ...report(), pools: [] }),
  ])
    assert.throws(
      () => verifyHostIisPools(bad),
      /IIS application pool evidence could not be verified/,
    )
})

function browser(t: TestContext) {
  const events: string[] = []
  const previous = Object.getOwnPropertyDescriptor(globalThis, 'window')
  Object.defineProperty(globalThis, 'window', {
    configurable: true,
    value: { dispatchEvent: (event: Event) => events.push(event.type) },
  })
  t.after(() => {
    if (previous) Object.defineProperty(globalThis, 'window', previous)
    else Reflect.deleteProperty(globalThis, 'window')
  })
  return events
}

test('the live host read verifies pools and refuses malformed pools before rendering', async (t) => {
  browser(t)
  let body: unknown = hostMetrics(report([pool(1, 'running', 0), pool(2, 'disabled', 12)]))
  const urls: string[] = []
  t.mock.method(globalThis, 'fetch', async (path: string) => {
    urls.push(path)
    return Response.json(body)
  })
  const result = await hostApi.metrics('agent-a', new AbortController().signal)
  assert.deepEqual(
    result.telemetry?.iis_pools?.pools.map((item) => [item.label, item.recycles.recycles]),
    [
      ['Gateway pool 1', 0],
      ['Gateway pool 2', 12],
    ],
  )
  assert.deepEqual(urls, ['/api/monitoring/host-metrics?source=agent-a'])
  body = hostMetrics({ ...report(), pools: [{ ...pool(1), completeness: 'partial' }] })
  await assert.rejects(hostApi.metrics('agent-a', new AbortController().signal), INVALID)
})

test('a cancelled live read sends nothing and an expired session is signalled, not rendered', async (t) => {
  const events = browser(t)
  const fetch = t.mock.method(globalThis, 'fetch', async () =>
    Response.json({ detail: 'Sign in again.' }, { status: 401 }),
  )
  const controller = new AbortController()
  controller.abort()
  await assert.rejects(hostApi.metrics('agent-a', controller.signal), { name: 'AbortError' })
  assert.equal(fetch.mock.callCount(), 0)
  await assert.rejects(hostApi.metrics('agent-a', new AbortController().signal), {
    name: 'ConsoleReadError',
  })
  assert.deepEqual(events, ['console-session-expired'])
})

test('saved latest host evidence verifies captured labels and refuses malformed pools', async (t) => {
  browser(t)
  const saved = (pools: unknown) => ({
    id: 'd'.repeat(32),
    source: 'agent-a',
    kind: 'host',
    checked_at: SAMPLE,
    collected_at: SAMPLE,
    limitations: [],
    report: hostMetrics(pools),
  })
  let body: unknown = saved(report([{ ...pool(1), label: 'Captured label' }]))
  t.mock.method(globalThis, 'fetch', async () => Response.json(body))
  const result = await readSavedMetrics('host', 'agent-a', new AbortController().signal)
  assert.equal(
    result?.kind === 'host' && result.report.telemetry?.iis_pools?.pools[0].label,
    'Captured label',
  )
  body = saved({
    ...report(),
    pools: [{ ...pool(1), recycles: { ...recycles(0), recycles: '0' } }],
  })
  await assert.rejects(readSavedMetrics('host', 'agent-a', new AbortController().signal), INVALID)
  const aborted = new AbortController()
  aborted.abort()
  await assert.rejects(readSavedMetrics('host', 'agent-a', aborted.signal), { name: 'AbortError' })
})

const HOUR = '2026-10-15T09:00:00.000Z'

function capture(overrides: Record<string, unknown> = {}) {
  return {
    id: 'b'.repeat(32),
    collected_at: '2026-10-15T09:10:00Z',
    checked_at: '2026-10-15T09:09:00Z',
    sampled_at: '2026-10-15T09:08:00Z',
    availability: 'partial',
    source_complete: false,
    database_engine: null,
    database_scope: null,
    stats_reset_at: null,
    database_metrics: [],
    windows: null,
    clock: null,
    iis_pools: report([pool(1, 'running', 0)], '2026-10-15T09:08:00Z'),
    ...overrides,
  }
}

function history(snapshots: unknown[], kind = 'host') {
  return {
    kind,
    source: 'host_one',
    hour_start: HOUR,
    hour_end: '2026-10-15T10:00:00.000Z',
    checked_at: '2026-10-15T10:05:00Z',
    selection_axis: 'collected_at',
    coverage: 'not_established',
    snapshots,
    interpretation: ['Snapshots are independent observations.'],
  }
}

test('labels are exact display text: case variants are distinct, exact duplicates refused', () => {
  const variants = iisPools(report([pool(1), { ...pool(2), label: 'GATEWAY POOL 1' }]), refuse)
  assert.deepEqual(
    variants?.pools.map((item) => item.label),
    ['Gateway pool 1', 'GATEWAY POOL 1'],
  )
  assert.throws(
    () => iisPools(report([pool(1), { ...pool(2), label: 'Gateway pool 1' }]), refuse),
    INVALID,
  )
})

const FIXED = 'The IIS application pool evidence could not be verified.'
const fixedRefusal = (error: unknown) =>
  error instanceof Error && error.name === 'Error' && error.message === FIXED

test('pool report times use the strict shared calendar parser', () => {
  for (const checkedAt of [
    '2026-02-30T08:00:00Z',
    '2025-02-29T08:00:00Z',
    '2026-10-21T24:00:00Z',
    '2026-10-21T08:00:00.1234567Z',
    '2026-10-21T08:00:00',
    '2026-10-21T08:00:00+24:00',
  ])
    assert.throws(() => iisPools(report([pool(1)], checkedAt), refuse), INVALID, checkedAt)
  for (const checkedAt of [
    '2024-02-29T08:00:00Z',
    '2026-10-21T08:00:00.000001Z',
    '2026-10-21T10:00:00.123456+02:00',
  ])
    assert.equal(iisPools(report([pool(1)], checkedAt), refuse)?.checked_at, checkedAt)
})

test('live pool timing is compared in exact microseconds and accepts equivalent offsets', () => {
  const accepted = [
    '2026-10-21T08:00:30Z',
    '2026-10-21T07:59:30Z',
    '2026-10-21T10:00:30+02:00',
    '2026-10-21T08:00:29.999999Z',
  ]
  for (const checkedAt of accepted)
    assert.equal(
      verifyHostIisPools(hostMetrics(report([pool(1)], checkedAt))).telemetry?.iis_pools
        ?.checked_at,
      checkedAt,
    )
  for (const checkedAt of ['2026-10-21T08:00:30.000001Z', '2026-10-21T07:59:29.999999Z'])
    assert.throws(() => verifyHostIisPools(hostMetrics(report([pool(1)], checkedAt))), fixedRefusal)
  // The result sample must equal the native snapshot time exactly; an equivalent offset is equal.
  const equivalent = { ...hostMetrics(report()), sampled_at: '2026-10-21T10:00:00+02:00' }
  assert.equal(verifyHostIisPools(equivalent).sampled_at, '2026-10-21T10:00:00+02:00')
  for (const sampledAt of ['2026-10-21T08:00:00.000001Z', '2026-02-30T08:00:00Z'])
    assert.throws(
      () => verifyHostIisPools({ ...hostMetrics(report()), sampled_at: sampledAt }),
      fixedRefusal,
    )
})

test('malformed alias carriers get the fixed refusal, never a TypeError', () => {
  const windows = (extra: Record<string, unknown>) => ({ checked_at: SAMPLE, ...extra })
  // Absent or null carriers are empty; old valid absent fields stay accepted.
  for (const carrier of [windows({}), windows({ disks: null, network: undefined })])
    assert.ok(verifyHostIisPools(hostMetrics(report(), carrier)).telemetry?.iis_pools)
  const bad: HostMetrics[] = [
    hostMetrics(report(), windows({ disks: 5 })),
    hostMetrics(report(), windows({ network: [null] })),
    hostMetrics(report(), windows({ disk_latency: [{ resource_id: 7 }] })),
    hostMetrics(report(), windows({ disks: [{ resource_id: 'resource-0a000001' }] })),
    hostMetrics(report(), 'windows'),
    {
      ...hostMetrics(report()),
      telemetry: { checked_at: SAMPLE, windows: null, iis: { files: 'x' }, iis_pools: report() },
    } as HostMetrics,
    {
      ...hostMetrics(report()),
      telemetry: {
        checked_at: SAMPLE,
        windows: null,
        iis: { checked_at: SAMPLE, files: [{ resource_id: 'resource-0a000001' }] },
        iis_pools: report(),
      },
    } as HostMetrics,
  ]
  for (const value of bad) assert.throws(() => verifyHostIisPools(value), fixedRefusal)
})

test('live and saved reads refuse skewed pools and malformed carriers with the fixed error', async (t) => {
  browser(t)
  let body: unknown = null
  t.mock.method(globalThis, 'fetch', async () => Response.json(body))
  const saved = (report: HostMetrics) => ({
    id: 'd'.repeat(32),
    source: 'agent-a',
    kind: 'host',
    checked_at: SAMPLE,
    collected_at: SAMPLE,
    limitations: [],
    report,
  })
  const read = () => hostApi.metrics('agent-a', new AbortController().signal)
  const readSaved = () => readSavedMetrics('host', 'agent-a', new AbortController().signal)
  for (const value of [
    hostMetrics(report([pool(1)], '2026-10-21T08:00:30.000001Z')),
    { ...hostMetrics(report()), sampled_at: '2026-10-21T08:00:00.000001Z' },
    hostMetrics(report(), { checked_at: SAMPLE, disks: [null] }),
    hostMetrics(report(), { checked_at: SAMPLE, network: { 0: 'x' } }),
  ]) {
    body = value
    await assert.rejects(read(), fixedRefusal)
    body = saved(value)
    await assert.rejects(readSaved(), fixedRefusal)
  }
  body = hostMetrics(report([pool(1)], '2026-10-21T10:00:30+02:00'))
  assert.equal((await read()).telemetry?.iis_pools?.pools.length, 1)
  body = saved(hostMetrics(report([pool(1)], '2026-10-21T07:59:30Z')))
  const result = await readSaved()
  assert.equal(result?.kind === 'host' && result.report.telemetry?.iis_pools?.pools.length, 1)
})

test('selected-hour pool aliases stay disjoint from the projected Windows aliases', async (t) => {
  browser(t)
  const windows = (network: string, latency: string) => ({
    checked_at: '2026-10-15T09:08:00Z',
    cpu: { completeness: 'complete', utilization_percent: 0, window_seconds: 1, issues: [] },
    memory: {
      completeness: 'complete',
      total_bytes: 1,
      available_bytes: 1,
      used_bytes: 0,
      issues: [],
    },
    network: [
      {
        resource_id: network,
        completeness: 'complete',
        issues: [],
        received_bytes: '0',
        sent_bytes: '0',
        receive_error_packets: '0',
        transmit_error_packets: '0',
        receive_discard_packets: '0',
        transmit_discard_packets: '0',
        counter_semantics: 'native_cumulative_counter',
      },
    ],
    disk_latency: [
      {
        resource_id: latency,
        completeness: 'complete',
        issues: [],
        window_seconds: 2,
        completed_reads: '1',
        completed_writes: '1',
        read_latency_ms: 0,
        write_latency_ms: 0,
        unit: 'milliseconds',
        latency_semantics: 'native_counter_delta_mean',
      },
    ],
    handles: null,
  })
  let body: unknown = null
  t.mock.method(globalThis, 'fetch', async () => Response.json(body))
  const read = () => metricHistoryApi.read('host', 'host_one', HOUR, new AbortController().signal)
  body = history([capture({ windows: windows('resource-0c000001', 'resource-0c000002') })])
  const [accepted] = (await read()).snapshots
  assert.equal(accepted.iis_pools?.pools[0].recycles.recycles, 0)
  assert.equal(accepted.windows?.network.length, 1)
  // Refused with a null clock too; withheld disks and files are never needed for this check.
  for (const collided of [
    windows('resource-0a000001', 'resource-0c000002'),
    windows('resource-0c000001', 'resource-0a000001'),
  ]) {
    body = history([capture({ windows: collided, clock: null })])
    await assert.rejects(read(), /retained captures could not be verified/i)
  }
})

test('selected-hour pool timing is exact and strict', async (t) => {
  browser(t)
  let body: unknown = null
  t.mock.method(globalThis, 'fetch', async () => Response.json(body))
  const read = () => metricHistoryApi.read('host', 'host_one', HOUR, new AbortController().signal)
  for (const checkedAt of ['2026-10-15T09:08:30Z', '2026-10-15T11:07:30+02:00']) {
    body = history([capture({ iis_pools: report([pool(1)], checkedAt) })])
    assert.equal((await read()).snapshots[0].iis_pools?.checked_at, checkedAt)
  }
  for (const changes of [
    { iis_pools: report([pool(1)], '2026-10-15T09:08:30.000001Z') },
    { iis_pools: report([pool(1)], '2026-10-15T09:08:00.1234567Z') },
    { iis_pools: report([pool(1)], '2026-02-30T09:08:00Z') },
  ]) {
    body = history([capture(changes)])
    await assert.rejects(read(), /retained captures could not be verified/i)
  }
})

test('selected-hour reads carry pool-only captures and treat absent pools as unreported', async (t) => {
  browser(t)
  const legacy: Record<string, unknown> = capture({
    id: 'c'.repeat(32),
    collected_at: '2026-10-15T09:20:00Z',
  })
  delete legacy.iis_pools
  let body: unknown = history([capture(), legacy])
  t.mock.method(globalThis, 'fetch', async () => Response.json(body))
  const result = await metricHistoryApi.read('host', 'host_one', HOUR, new AbortController().signal)
  assert.equal(result.snapshots[0].windows, null)
  assert.equal(result.snapshots[0].iis_pools?.pools[0].state.state, 'running')
  assert.equal(result.snapshots[1].iis_pools, null)
  for (const bad of [
    // Database captures never carry pools, even without database metadata or a clock.
    history([capture()], 'database'),
    history([capture({ sampled_at: null })]),
    history([capture({ sampled_at: '2026-10-15T09:08:31Z' })]),
    history([capture({ iis_pools: { ...report(), pools: [] } })]),
    history([
      capture({
        sampled_at: null,
        availability: 'unavailable',
        clock: { outcome: 'unknown', reason: 'no_validated_response' },
      }),
    ]),
  ]) {
    body = bad
    const kind = (bad as { kind: 'host' | 'database' }).kind
    await assert.rejects(
      metricHistoryApi.read(kind, 'host_one', HOUR, new AbortController().signal),
      /retained captures could not be verified/i,
    )
  }
})
