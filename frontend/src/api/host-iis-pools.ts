import type { EvidenceState, HostMetrics } from './hosts'
import { isoMicros } from './host-clock.ts'

export type IisPoolStateName =
  | 'uninitialized'
  | 'initialized'
  | 'running'
  | 'disabling'
  | 'disabled'
  | 'shutdown_pending'
  | 'delete_pending'
  | 'unknown'
export type IisPoolStateObservation = EvidenceState & {
  completeness: 'complete' | 'unavailable'
  state: IisPoolStateName
}
export type IisPoolRecycleObservation = EvidenceState & {
  completeness: 'complete' | 'unavailable'
  recycles: number | null
}
export type IisPool = EvidenceState & {
  resource_id: string
  label: string
  state: IisPoolStateObservation
  recycles: IisPoolRecycleObservation
  count_semantics: 'native_point_observation'
  selection_semantics: 'configured_named_counters_with_duplicate_probe'
}
export type IisPools = {
  checked_at: string
  pools: IisPool[]
  scope: 'agent_host_local_app_pool_was_counters'
}

// Fixed Console mapping of the native state code; target acceptance is pending.
const STATE_TEXT: Record<Exclude<IisPoolStateName, 'unknown'>, string> = {
  uninitialized: 'Uninitialized',
  initialized: 'Initialized',
  running: 'Running',
  disabling: 'Disabling',
  disabled: 'Disabled',
  shutdown_pending: 'Shutdown pending',
  delete_pending: 'Delete pending',
}
// Fixed backend issue texts; a wire message must agree with its typed code.
const issueMessages: Record<string, string> = {
  platform_unsupported: 'Native Windows metrics are unavailable on this platform.',
  source_unavailable: 'The configured source could not be read.',
  iis_pool_not_reported:
    'The counter provider did not report this configured application pool at this read; its existence and state are not inferred.',
  iis_pool_counter_unsupported:
    'The application pool counter did not report the accepted native raw counter type.',
  iis_pool_instance_ambiguous:
    'A second provider instance with this configured pool name was reported; both values are withheld.',
  iis_pool_ambiguity_unverified:
    'A second provider instance with this configured pool name could not be ruled out; this value is withheld.',
  iis_pool_state_unrecognized:
    'The native application pool state code is outside the accepted fixed mapping; the state is unknown.',
  invalid_iis_pool_sample: 'The native application pool counter result is invalid.',
}
const RECYCLE_REASONS = new Set(
  Object.keys(issueMessages).filter((code) => code !== 'iis_pool_state_unrecognized'),
)
const STATE_REASONS = new Set(Object.keys(issueMessages))
const MAX_POOLS = 8
const MAX_LABEL = 64
// The backend's nested report skew, compared in exact microseconds.
const MAX_SKEW_US = 30_000_000n
const U32_MAX = 2 ** 32 - 1
const hostPoolError = 'The IIS application pool evidence could not be verified.'
// Python isprintable: no control, format, surrogate, private-use, unassigned or non-space separator.
const NON_PRINTABLE = /[\p{C}\p{Zl}\p{Zp}]|(?! )\p{Zs}/u

function record(value: unknown, refuse: () => never): Record<string, unknown> {
  return value !== null && typeof value === 'object' && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : refuse()
}

// The shared strict calendar parser: real dates, 1-6 fractional digits and an aware offset.
function time(value: unknown, refuse: () => never): string {
  isoMicros(value, refuse)
  return value as string
}

function fixedIssues(value: unknown, reasons: Set<string>, refuse: () => never) {
  if (!Array.isArray(value) || value.length > 16) refuse()
  return value.map((issue) => {
    const entry = record(issue, refuse)
    const code = typeof entry.code === 'string' && reasons.has(entry.code) ? entry.code : refuse()
    if (entry.message !== issueMessages[code]) refuse()
    return { code, message: issueMessages[code] }
  })
}

function stateObservation(value: unknown, refuse: () => never): IisPoolStateObservation {
  const item = record(value, refuse)
  const state =
    typeof item.state === 'string' &&
    (item.state === 'unknown' || Object.hasOwn(STATE_TEXT, item.state))
      ? (item.state as IisPoolStateName)
      : refuse()
  const issues = fixedIssues(item.issues, STATE_REASONS, refuse)
  const known = state !== 'unknown'
  if (
    known
      ? item.completeness !== 'complete' || issues.length !== 0
      : item.completeness !== 'unavailable' || issues.length !== 1
  )
    refuse()
  return { completeness: known ? 'complete' : 'unavailable', issues, state }
}

function recycleObservation(value: unknown, refuse: () => never): IisPoolRecycleObservation {
  const item = record(value, refuse)
  const issues = fixedIssues(item.issues, RECYCLE_REASONS, refuse)
  const recycles = item.recycles
  if (recycles === null || recycles === undefined) {
    if (item.completeness !== 'unavailable' || issues.length !== 1) refuse()
    return { completeness: 'unavailable', issues, recycles: null }
  }
  // A strict JSON integer only: booleans, strings and fractional or wide numbers are refused.
  if (
    typeof recycles !== 'number' ||
    !Number.isInteger(recycles) ||
    recycles < 0 ||
    recycles > U32_MAX ||
    item.completeness !== 'complete' ||
    issues.length !== 0
  )
    refuse()
  return { completeness: 'complete', issues, recycles }
}

function label(value: unknown, refuse: () => never): string {
  return typeof value === 'string' &&
    [...value].length >= 1 &&
    [...value].length <= MAX_LABEL &&
    value === value.trim() &&
    !NON_PRINTABLE.test(value)
    ? value
    : refuse()
}

function pool(value: unknown, refuse: () => never): IisPool {
  const item = record(value, refuse)
  if (
    typeof item.resource_id !== 'string' ||
    !/^resource-[0-9a-f]{8,32}$/.test(item.resource_id) ||
    item.count_semantics !== 'native_point_observation' ||
    item.selection_semantics !== 'configured_named_counters_with_duplicate_probe' ||
    fixedIssues(item.issues, STATE_REASONS, refuse).length !== 0
  )
    refuse()
  const state = stateObservation(item.state, refuse)
  const recycles = recycleObservation(item.recycles, refuse)
  const ambiguous = [state, recycles].map((side) =>
    side.issues.some((issue) => issue.code === 'iis_pool_instance_ambiguous'),
  )
  // A reported second instance withholds both facts, never only one.
  if (ambiguous[0] !== ambiguous[1]) refuse()
  const known = [state, recycles].filter((side) => side.completeness === 'complete').length
  const completeness = known === 2 ? 'complete' : known === 0 ? 'unavailable' : 'partial'
  if (item.completeness !== completeness) refuse()
  return {
    completeness,
    issues: [],
    resource_id: item.resource_id,
    label: label(item.label, refuse),
    state,
    recycles,
    count_semantics: 'native_point_observation',
    selection_semantics: 'configured_named_counters_with_duplicate_probe',
  }
}

/**
 * Copies only allowlisted fields. Absent or null is unreported: it does not establish that
 * the agent reader is disabled, and it never means a stopped pool or zero recycles.
 */
export function iisPools(value: unknown, refuse: () => never): IisPools | null {
  if (value === undefined || value === null) return null
  const item = record(value, refuse)
  const entries: unknown[] = Array.isArray(item.pools) ? item.pools : refuse()
  if (
    item.scope !== 'agent_host_local_app_pool_was_counters' ||
    entries.length < 1 ||
    entries.length > MAX_POOLS
  )
    refuse()
  const pools = entries.map((entry) => pool(entry, refuse))
  if (
    new Set(pools.map((entry) => entry.resource_id)).size !== pools.length ||
    new Set(pools.map((entry) => entry.label)).size !== pools.length
  )
    refuse()
  return {
    checked_at: time(item.checked_at, refuse),
    pools,
    scope: 'agent_host_local_app_pool_was_counters',
  }
}

/**
 * Pool evidence belongs to its containing native sample within the nested report skew.
 * Exact microseconds: offset-equivalent instants match, and 30 s plus 1 us does not.
 */
export function poolsMatchSample(
  pools: IisPools,
  sampledAt: unknown,
  refuse: () => never,
): boolean {
  if (sampledAt === null) return false
  const difference = isoMicros(pools.checked_at, refuse) - isoMicros(sampledAt, refuse)
  return difference >= -MAX_SKEW_US && difference <= MAX_SKEW_US
}

/** Pool aliases are their own namespace: never a Windows or IIS file alias. */
export function poolAliasesDisjoint(pools: IisPools, others: Iterable<string>): boolean {
  const taken = new Set(others)
  return !pools.pools.some((entry) => taken.has(entry.resource_id))
}

/** Aliases of one optional carrier; an absent carrier is empty, a malformed one is refused. */
function aliases(value: unknown, refuse: () => never): string[] {
  if (value === undefined || value === null) return []
  if (!Array.isArray(value)) refuse()
  return value.map((item) => {
    const entry = record(item, refuse)
    return typeof entry.resource_id === 'string' ? entry.resource_id : refuse()
  })
}

export function verifyHostIisPools(result: HostMetrics): HostMetrics {
  const refuse = (): never => {
    throw new Error(hostPoolError)
  }
  if (!result.telemetry) return result
  const telemetry = result.telemetry
  const pools = iisPools((telemetry as { iis_pools?: unknown }).iis_pools, refuse)
  if (pools) {
    if (
      result.sampled_at === null ||
      isoMicros(result.sampled_at, refuse) !== isoMicros(telemetry.checked_at, refuse) ||
      !poolsMatchSample(pools, telemetry.checked_at, refuse)
    )
      refuse()
    // Pool aliases are their own namespace: never a Windows or IIS file alias. Carriers are
    // shape-checked here so malformed evidence gets the fixed refusal, never a TypeError.
    const windows: unknown = telemetry.windows
    const iis: unknown = telemetry.iis
    const windowsItem = windows === null || windows === undefined ? {} : record(windows, refuse)
    const iisItem = iis === null || iis === undefined ? {} : record(iis, refuse)
    const others = [
      ...aliases(iisItem.files, refuse),
      ...aliases(windowsItem.disks, refuse),
      ...aliases(windowsItem.network, refuse),
      ...aliases(windowsItem.disk_latency, refuse),
    ]
    if (!poolAliasesDisjoint(pools, others)) refuse()
  }
  return { ...result, telemetry: { ...telemetry, iis_pools: pools } }
}

// Short fixed operator labels for each verified reason code; never native or exception text.
const REASON_TEXT: Record<string, string> = {
  platform_unsupported: 'not supported on this agent platform',
  source_unavailable: 'could not be read',
  iis_pool_not_reported: 'pool not reported by the host',
  iis_pool_counter_unsupported: 'unsupported counter format',
  iis_pool_instance_ambiguous: 'more than one pool matched this name',
  iis_pool_ambiguity_unverified: 'pool match could not be confirmed',
  iis_pool_state_unrecognized: 'unrecognized state',
  invalid_iis_pool_sample: 'invalid value',
}

function unknownText(item: EvidenceState): string {
  return `Unknown: ${item.issues.map((issue) => REASON_TEXT[issue.code] ?? 'not verified').join('; ')}`
}

/** Neutral state text: a reported state is not health, availability or a cause. */
export function poolStateText(item: IisPoolStateObservation): string {
  return item.state === 'unknown' ? unknownText(item) : STATE_TEXT[item.state]
}

/** A point count; zero is an observed zero and no rate or increase is implied. */
export function poolRecycleText(item: IisPoolRecycleObservation): string {
  return item.recycles === null ? unknownText(item) : item.recycles.toLocaleString('en-US')
}

/** Plain source-evidence wording for a pool's derived completeness. */
export function poolEvidenceText(item: IisPool): string {
  if (item.completeness === 'complete') return 'Both values reported'
  return item.completeness === 'partial' ? 'Some values unknown' : 'Values not verified'
}
