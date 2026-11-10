import type { EvidenceState, HostMetrics } from './hosts'

export type DiskLatencyVolume = EvidenceState & {
  resource_id: string
  window_seconds: number | null
  completed_reads: string | null
  completed_writes: string | null
  read_latency_ms: number | null
  write_latency_ms: number | null
  unit: 'milliseconds'
  latency_semantics: 'native_counter_delta_mean'
}

const unsigned64Max = 2n ** 64n - 1n
const maximumLatencyMs = 3_600_000
// Fixed backend issue texts; a wire message must agree with its typed code.
const issueMessages: Record<string, string> = {
  platform_unsupported: 'Native Windows metrics are unavailable on this platform.',
  source_unavailable: 'The configured source could not be read.',
  invalid_disk_latency_sample: 'Disk latency counters or sample timing are invalid.',
  disk_latency_unsupported:
    'The configured volume does not report the expected native latency counter type.',
  volume_identity_changed:
    "The configured volume's native identity changed; latency continuity is not claimed.",
  first_disk_latency_sample: 'Disk latency needs a second valid sample of the same volume.',
  stale_disk_latency_sample:
    'The disk latency sample interval exceeds the configured limit; a new baseline was started.',
  short_disk_latency_interval:
    'The disk latency sample interval is shorter than one second; the earlier baseline is kept.',
  disk_latency_counter_reset:
    'Disk latency counters decreased or were inconsistent; a new baseline was started.',
  disk_latency_timing_incoherent:
    'Native disk counter timestamps did not advance; a new baseline was started.',
  no_completed_reads:
    'No read operations completed in the observed window; read latency is unknown.',
  no_completed_writes:
    'No write operations completed in the observed window; write latency is unknown.',
}
// Each state accepts only its own reasons, mirroring the backend contract.
const unavailableReasons = new Set([
  'platform_unsupported',
  'source_unavailable',
  'invalid_disk_latency_sample',
  'disk_latency_unsupported',
  'volume_identity_changed',
])
const baselineReasons = new Set([
  'first_disk_latency_sample',
  'stale_disk_latency_sample',
  'short_disk_latency_interval',
  'disk_latency_counter_reset',
  'disk_latency_timing_incoherent',
  'volume_identity_changed',
])
const hostDiskLatencyError = 'The host disk latency evidence could not be verified.'

function record(value: unknown, refuse: () => never): Record<string, unknown> {
  return value !== null && typeof value === 'object' && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : refuse()
}

function count(value: unknown, refuse: () => never): string | null {
  if (value === null) return null
  // Whole-string exact decimal text only (no `m` flag), checked before BigInt trims anything.
  return typeof value === 'string' &&
    /^(0|[1-9]\d{0,19})$/.test(value) &&
    BigInt(value) <= unsigned64Max
    ? value
    : refuse()
}

function bounded(value: unknown, minimum: number, maximum: number, refuse: () => never) {
  if (value === null) return null
  return typeof value === 'number' && Number.isFinite(value) && value >= minimum && value <= maximum
    ? value
    : refuse()
}

function volume(value: unknown, refuse: () => never): DiskLatencyVolume {
  const item = record(value, refuse)
  if (
    typeof item.resource_id !== 'string' ||
    !/^resource-[0-9a-f]{8,32}$/.test(item.resource_id) ||
    (item.completeness !== 'complete' &&
      item.completeness !== 'partial' &&
      item.completeness !== 'unavailable') ||
    item.unit !== 'milliseconds' ||
    item.latency_semantics !== 'native_counter_delta_mean' ||
    !Array.isArray(item.issues) ||
    item.issues.length > 16
  )
    refuse()
  const issues = item.issues.map((issue) => {
    const entry = record(issue, refuse)
    const code =
      typeof entry.code === 'string' && Object.hasOwn(issueMessages, entry.code)
        ? entry.code
        : refuse()
    if (entry.message !== issueMessages[code]) refuse()
    return { code, message: issueMessages[code] }
  })
  const parsed: DiskLatencyVolume = {
    resource_id: item.resource_id,
    completeness: item.completeness,
    issues,
    window_seconds: bounded(item.window_seconds, 1, 3600, refuse),
    completed_reads: count(item.completed_reads, refuse),
    completed_writes: count(item.completed_writes, refuse),
    read_latency_ms: bounded(item.read_latency_ms, 0, maximumLatencyMs, refuse),
    write_latency_ms: bounded(item.write_latency_ms, 0, maximumLatencyMs, refuse),
    unit: 'milliseconds',
    latency_semantics: 'native_counter_delta_mean',
  }
  if (!closedState(parsed)) refuse()
  return parsed
}

function closedState(item: DiskLatencyVolume): boolean {
  const codes = item.issues.map((issue) => issue.code)
  const values = [
    item.window_seconds,
    item.completed_reads,
    item.completed_writes,
    item.read_latency_ms,
    item.write_latency_ms,
  ]
  if (item.completeness !== 'complete' && item.window_seconds === null) {
    const reasons = item.completeness === 'unavailable' ? unavailableReasons : baselineReasons
    return codes.length === 1 && reasons.has(codes[0]) && values.every((value) => value === null)
  }
  if (
    item.completeness === 'unavailable' ||
    item.window_seconds === null ||
    item.completed_reads === null ||
    item.completed_writes === null
  )
    return false
  const expected: string[] = []
  for (const [operations, latency, code] of [
    [item.completed_reads, item.read_latency_ms, 'no_completed_reads'],
    [item.completed_writes, item.write_latency_ms, 'no_completed_writes'],
  ] as const) {
    if (operations === '0') {
      if (latency !== null) return false
      expected.push(code)
    } else if (latency === null) return false
  }
  return item.completeness === 'complete'
    ? expected.length === 0 && codes.length === 0
    : expected.length > 0 && codes.join() === expected.join()
}

/** Copies only allowlisted fields; an absent list (legacy or disabled) is unreported, never zero. */
export function diskLatencyVolumes(value: unknown, refuse: () => never): DiskLatencyVolume[] {
  if (value === undefined) return []
  if (!Array.isArray(value) || value.length > 8) refuse()
  const volumes = value.map((item) => volume(item, refuse))
  if (new Set(volumes.map((item) => item.resource_id)).size !== volumes.length) refuse()
  return volumes
}

export function verifyHostDiskLatency(result: HostMetrics): HostMetrics {
  const windows = result.telemetry?.windows
  if (!result.telemetry || !windows) return result
  const refuse = (): never => {
    throw new Error(hostDiskLatencyError)
  }
  const volumes = diskLatencyVolumes(windows.disk_latency, refuse)
  // Latency aliases are a separate namespace from disk and network aliases.
  const others = new Set([
    ...(windows.disks ?? []).map((disk) => disk.resource_id),
    ...(windows.network ?? []).map((item) => item.resource_id),
  ])
  if (volumes.some((item) => others.has(item.resource_id))) refuse()
  return {
    ...result,
    telemetry: { ...result.telemetry, windows: { ...windows, disk_latency: volumes } },
  }
}

export function operationCount(value: string | null): string {
  return value === null ? 'Unknown' : BigInt(value).toLocaleString('en-US')
}

/** A positive mean never displays as zero; measured zero stays `0 ms`. */
export function latencyText(value: number | null): string {
  if (value === null) return 'Unknown'
  if (value === 0) return '0 ms'
  if (value < 0.001) return 'Less than 0.001 ms (positive)'
  return `${value.toLocaleString('en-US', { maximumFractionDigits: 3 })} ms`
}

export function windowText(value: number | null): string {
  return value === null
    ? 'Not reported'
    : `${value.toLocaleString('en-US', { maximumFractionDigits: 3 })} s`
}
