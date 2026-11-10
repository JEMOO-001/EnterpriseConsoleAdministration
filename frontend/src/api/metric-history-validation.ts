import type { DatabaseMetric } from './database'
import type { EvidenceState } from './hosts'
import type { MetricCaptureHistory, MetricCaptureSnapshot, MetricKind } from './metric-history'
import { networkInterfaces } from './host-network.ts'
import { diskLatencyVolumes } from './host-disk-latency.ts'
import { systemHandles } from './host-handles.ts'
import { restartIndicators } from './host-restart-indicators.ts'
import { checkClockCarrier, hostClock } from './host-clock.ts'
import { iisPools, poolAliasesDisjoint, poolsMatchSample } from './host-iis-pools.ts'

const verificationError =
  'The retained captures could not be verified for the selected source and UTC hour.'
const metricNames = [
  'sessions_total',
  'sessions_active',
  'sessions_idle',
  'sessions_idle_in_transaction',
  'sessions_idle_in_transaction_aborted',
  'sessions_fastpath',
  'sessions_disabled',
  'sessions_unknown',
  'sessions_blocked',
  'active_queries_over_30_seconds',
  'transactions_committed',
  'transactions_rolled_back',
  'deadlocks',
  'cache_blocks_hit',
  'disk_blocks_read',
  'database_size_bytes',
  'sessions_dormant',
  'sessions_preconnect',
  'active_requests_over_30_seconds',
  'database_allocated_bytes',
  'sessions_inactive',
  'sessions_killed',
  'sessions_cached',
  'sessions_sniped',
  'sessions_blocking_unknown',
] as const

function refuse(): never {
  throw new Error(verificationError)
}
function record(value: unknown): Record<string, unknown> {
  return value !== null && typeof value === 'object' && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : refuse()
}
function choice<const T extends readonly string[]>(value: unknown, values: T): T[number] {
  return typeof value === 'string' && values.includes(value) ? value : refuse()
}
function time(value: unknown): string {
  return typeof value === 'string' &&
    /^\d{4}-\d\d-\d\dT.*(?:Z|[+-]\d\d:\d\d)$/.test(value) &&
    Number.isFinite(Date.parse(value))
    ? value
    : refuse()
}
const optionalTime = (value: unknown) => (value === null ? null : time(value))
function boolean(value: unknown): boolean {
  return typeof value === 'boolean' ? value : refuse()
}
function boundedNumber(value: unknown, maximum: number, integer = false): number | null {
  return value === null
    ? null
    : typeof value === 'number' &&
        Number.isFinite(value) &&
        value >= 0 &&
        value <= maximum &&
        (!integer || Number.isInteger(value))
      ? value
      : refuse()
}
function evidence(value: Record<string, unknown>): EvidenceState {
  if (!Array.isArray(value.issues) || value.issues.length > 16) refuse()
  return {
    completeness: choice(value.completeness, ['complete', 'partial', 'unavailable']),
    issues: value.issues.map((issue) => {
      const item = record(issue)
      if (
        typeof item.code !== 'string' ||
        !/^[a-z_]{1,48}$/.test(item.code) ||
        typeof item.message !== 'string' ||
        item.message.length > 512
      )
        refuse()
      return { code: item.code, message: item.message }
    }),
  }
}
function databaseMetric(value: unknown): DatabaseMetric {
  const item = record(value)
  const missing =
    item.missing === null ? null : choice(item.missing, ['not_reported', 'invalid_value'])
  let exact: string | null = null
  const numeric = boundedNumber(item.value, Number(2n ** 63n - 1n), true)
  if (numeric === null) {
    if (item.exact_value !== null || missing === null) refuse()
  } else {
    if (
      typeof item.exact_value !== 'string' ||
      !/^(0|[1-9]\d{0,18})$/.test(item.exact_value) ||
      BigInt(item.exact_value) > 2n ** 63n - 1n ||
      Number(item.exact_value) !== numeric ||
      missing !== null
    )
      refuse()
    exact = item.exact_value
  }
  return {
    name: choice(item.name, metricNames),
    value: numeric,
    exact_value: exact,
    unit: choice(item.unit, ['sessions', 'requests', 'transactions', 'events', 'blocks', 'bytes']),
    kind: choice(item.kind, ['gauge', 'counter']),
    missing,
  }
}
function snapshot(value: unknown, kind: MetricKind): MetricCaptureSnapshot {
  const item = record(value)
  if (
    typeof item.id !== 'string' ||
    !/^[a-f0-9]{32}$/.test(item.id) ||
    !Array.isArray(item.database_metrics) ||
    item.database_metrics.length > 32
  )
    refuse()
  const metrics = item.database_metrics.map(databaseMetric)
  if (new Set(metrics.map((metric) => metric.name)).size !== metrics.length) refuse()
  let windows: MetricCaptureSnapshot['windows'] = null
  if (item.windows !== null) {
    const native = record(item.windows)
    const cpu = record(native.cpu)
    const memory = record(native.memory)
    const window = boundedNumber(cpu.window_seconds, 3600)
    if (window === 0) refuse()
    const network = networkInterfaces(native.network, refuse)
    const diskLatency = diskLatencyVolumes(native.disk_latency, refuse)
    const aliases = [...network, ...diskLatency].map((item) => item.resource_id)
    if (new Set(aliases).size !== aliases.length) refuse()
    windows = {
      checked_at: time(native.checked_at),
      cpu: {
        ...evidence(cpu),
        utilization_percent: boundedNumber(cpu.utilization_percent, 100),
        window_seconds: window,
      },
      memory: {
        ...evidence(memory),
        total_bytes: boundedNumber(memory.total_bytes, Number(2n ** 64n - 1n), true),
        available_bytes: boundedNumber(memory.available_bytes, Number(2n ** 64n - 1n), true),
        used_bytes: boundedNumber(memory.used_bytes, Number(2n ** 64n - 1n), true),
      },
      network,
      disk_latency: diskLatency,
      handles: systemHandles(native.handles, refuse),
      restart_indicators: restartIndicators(native.restart_indicators, refuse),
    }
  }
  const engine =
    item.database_engine === null
      ? null
      : choice(item.database_engine, ['postgresql', 'sqlserver', 'oracle'])
  const scope =
    item.database_scope === null
      ? null
      : choice(item.database_scope, ['connected_database', 'instance_current_container'])
  const reset = optionalTime(item.stats_reset_at)
  const clock = hostClock(item.clock, refuse)
  // Absent (earlier or pool-free captures) is unreported, never a stopped pool.
  const pools = iisPools(item.iis_pools, refuse)
  if (
    kind === 'host'
      ? metrics.length !== 0 || engine !== null || scope !== null || reset !== null
      : windows !== null || scope === null || clock !== null || pools !== null
  )
    refuse()
  if (pools && !poolsMatchSample(pools, optionalTime(item.sampled_at), refuse)) refuse()
  // Only aliases this projection still represents; withheld disks and files stay withheld.
  if (
    pools &&
    windows &&
    !poolAliasesDisjoint(
      pools,
      [...windows.network, ...windows.disk_latency].map((entry) => entry.resource_id),
    )
  )
    refuse()
  const projected: MetricCaptureSnapshot = {
    id: item.id,
    collected_at: time(item.collected_at),
    checked_at: time(item.checked_at),
    sampled_at: optionalTime(item.sampled_at),
    availability: choice(item.availability, [
      'available',
      'partial',
      'setup_required',
      'unavailable',
    ]),
    source_complete: boolean(item.source_complete),
    database_engine: engine,
    database_scope: scope,
    stats_reset_at: reset,
    database_metrics: metrics,
    windows,
    clock,
    iis_pools: pools,
  }
  // A capture has no failure code; only the invariants it represents are checked.
  if (clock)
    checkClockCarrier(
      clock,
      {
        checked_at: projected.checked_at,
        sampled_at: projected.sampled_at,
        availability: projected.availability,
        complete: projected.source_complete,
        native_present: windows !== null || pools !== null,
      },
      refuse,
    )
  return projected
}

export function metricCaptureHistory(
  value: unknown,
  kind: MetricKind,
  source: string,
  hour: string,
): MetricCaptureHistory {
  const item = record(value)
  const start = Date.parse(time(hour))
  const end = start + 3_600_000
  if (
    item.kind !== kind ||
    item.source !== source ||
    item.selection_axis !== 'collected_at' ||
    item.coverage !== 'not_established' ||
    Date.parse(time(item.hour_start)) !== start ||
    Date.parse(time(item.hour_end)) !== end ||
    !Array.isArray(item.snapshots) ||
    item.snapshots.length > 80 ||
    !Array.isArray(item.interpretation) ||
    item.interpretation.length > 8 ||
    item.interpretation.some((note) => typeof note !== 'string' || note.length > 2048)
  )
    refuse()
  const snapshots = item.snapshots.map((value) => snapshot(value, kind))
  const identifiers = new Set<string>()
  let previous = -Infinity
  for (const capture of snapshots) {
    const captured = Date.parse(capture.collected_at)
    if (identifiers.has(capture.id) || captured < start || captured >= end || captured < previous)
      refuse()
    identifiers.add(capture.id)
    previous = captured
  }
  return {
    kind,
    source,
    hour_start: time(item.hour_start),
    hour_end: time(item.hour_end),
    checked_at: time(item.checked_at),
    selection_axis: 'collected_at',
    coverage: 'not_established',
    snapshots,
    interpretation: item.interpretation as string[],
  }
}
