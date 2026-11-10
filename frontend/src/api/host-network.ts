import type { EvidenceState, HostMetrics } from './hosts'

export const networkCounterNames = [
  'received_bytes',
  'sent_bytes',
  'receive_error_packets',
  'transmit_error_packets',
  'receive_discard_packets',
  'transmit_discard_packets',
] as const
export type NetworkCounterName = (typeof networkCounterNames)[number]
export type NetworkInterface = EvidenceState & {
  completeness: 'complete' | 'unavailable'
  resource_id: string
  counter_semantics: 'native_cumulative_counter'
} & Record<NetworkCounterName, string | null>

const unsigned64Max = 2n ** 64n - 1n
// Fixed backend issue texts; a wire message must agree with its typed code.
const issueMessages: Record<string, string> = {
  platform_unsupported: 'Native Windows metrics are unavailable on this platform.',
  source_unavailable: 'The configured source could not be read.',
  invalid_network_sample: 'Network interface counters or identity are invalid.',
  network_interface_unsupported: 'The configured interface type does not report usable counters.',
}
const hostNetworkError = 'The host network evidence could not be verified.'

function record(value: unknown, refuse: () => never): Record<string, unknown> {
  return value !== null && typeof value === 'object' && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : refuse()
}

function counter(value: unknown, refuse: () => never): string | null {
  if (value === null) return null
  // Exact decimal text only; a JSON number cannot represent every unsigned 64-bit counter.
  // Without the `m` flag JavaScript `^`/`$` anchor the whole input, so line terminators
  // and padding are refused before BigInt (which would trim whitespace) is reached.
  return typeof value === 'string' &&
    /^(0|[1-9]\d{0,19})$/.test(value) &&
    BigInt(value) <= unsigned64Max
    ? value
    : refuse()
}

function networkInterface(value: unknown, refuse: () => never): NetworkInterface {
  const item = record(value, refuse)
  if (
    typeof item.resource_id !== 'string' ||
    !/^resource-[0-9a-f]{8,32}$/.test(item.resource_id) ||
    (item.completeness !== 'complete' && item.completeness !== 'unavailable') ||
    item.counter_semantics !== 'native_cumulative_counter' ||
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
  const counters = Object.fromEntries(
    networkCounterNames.map((name) => [name, counter(item[name], refuse)]),
  ) as Record<NetworkCounterName, string | null>
  const values = Object.values(counters)
  if (
    item.completeness === 'complete'
      ? issues.length !== 0 || values.some((value) => value === null)
      : issues.length === 0 || values.some((value) => value !== null)
  )
    refuse()
  return {
    resource_id: item.resource_id,
    completeness: item.completeness,
    issues,
    counter_semantics: 'native_cumulative_counter',
    ...counters,
  }
}

/** Copies only allowlisted fields; an absent list (legacy or disabled) is unknown, never zero. */
export function networkInterfaces(value: unknown, refuse: () => never): NetworkInterface[] {
  if (value === undefined) return []
  if (!Array.isArray(value) || value.length > 8) refuse()
  const interfaces = value.map((item) => networkInterface(item, refuse))
  if (new Set(interfaces.map((item) => item.resource_id)).size !== interfaces.length) refuse()
  return interfaces
}

export function verifyHostNetwork(result: HostMetrics): HostMetrics {
  const windows = result.telemetry?.windows
  if (!result.telemetry || !windows) return result
  const refuse = (): never => {
    throw new Error(hostNetworkError)
  }
  return {
    ...result,
    telemetry: {
      ...result.telemetry,
      windows: { ...windows, network: networkInterfaces(windows.network, refuse) },
    },
  }
}

export function networkCounter(value: string | null): string {
  return value === null ? 'Unknown' : BigInt(value).toLocaleString('en-US')
}
