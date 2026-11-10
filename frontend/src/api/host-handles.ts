import type { EvidenceState, HostMetrics } from './hosts'

export type SystemHandles = EvidenceState & {
  completeness: 'complete' | 'unavailable'
  handle_count: number | null
  scope: 'system'
  unit: 'handles'
  count_semantics: 'native_point_observation'
}

// Unsigned DWORD; every value in this range is exactly representable as a JavaScript number.
const dwordMax = 4_294_967_295
// Fixed backend issue texts; a wire message must agree with its typed code.
const issueMessages: Record<string, string> = {
  platform_unsupported: 'Native Windows metrics are unavailable on this platform.',
  source_unavailable: 'The configured source could not be read.',
  invalid_handle_sample: 'The native system handle count is invalid.',
}
const hostHandlesError = 'The host handle count evidence could not be verified.'

function record(value: unknown, refuse: () => never): Record<string, unknown> {
  return value !== null && typeof value === 'object' && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : refuse()
}

function count(value: unknown, refuse: () => never): number | null {
  if (value === null) return null
  return typeof value === 'number' && Number.isInteger(value) && value >= 0 && value <= dwordMax
    ? value
    : refuse()
}

/**
 * Copies only allowlisted fields. Absent or null is unreported: it does not establish
 * that the agent reader is disabled, and it is never zero.
 */
export function systemHandles(value: unknown, refuse: () => never): SystemHandles | null {
  if (value === undefined || value === null) return null
  const item = record(value, refuse)
  if (
    (item.completeness !== 'complete' && item.completeness !== 'unavailable') ||
    item.scope !== 'system' ||
    item.unit !== 'handles' ||
    item.count_semantics !== 'native_point_observation' ||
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
  const handleCount = count(item.handle_count, refuse)
  if (
    item.completeness === 'complete'
      ? issues.length !== 0 || handleCount === null
      : issues.length !== 1 || handleCount !== null
  )
    refuse()
  return {
    completeness: item.completeness,
    issues,
    handle_count: handleCount,
    scope: 'system',
    unit: 'handles',
    count_semantics: 'native_point_observation',
  }
}

export function verifyHostHandles(result: HostMetrics): HostMetrics {
  const windows = result.telemetry?.windows
  if (!result.telemetry || !windows) return result
  const refuse = (): never => {
    throw new Error(hostHandlesError)
  }
  return {
    ...result,
    telemetry: {
      ...result.telemetry,
      windows: { ...windows, handles: systemHandles(windows.handles, refuse) },
    },
  }
}

/** A measured zero stays `0`; only a missing count reads Unknown. */
export function handleCountText(value: number | null): string {
  return value === null ? 'Unknown' : value.toLocaleString('en-US')
}
