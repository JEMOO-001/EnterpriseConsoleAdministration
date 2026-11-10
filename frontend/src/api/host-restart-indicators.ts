import type { EvidenceState, HostMetrics } from './hosts'

export type RestartIndicatorName =
  'component_servicing' | 'windows_update' | 'delayed_file_operations'
export type RestartIndicatorState = 'observed' | 'not_observed' | 'unknown'
export type RestartIndicatorObservation = EvidenceState & {
  completeness: 'complete' | 'unavailable'
  indicator: RestartIndicatorName
  state: RestartIndicatorState
}
export type RestartIndicators = EvidenceState & {
  indicators: RestartIndicatorObservation[]
  scope: 'agent_host_fixed_local_registry'
  coverage: 'selected_indicators_only'
  presence_semantics: 'sequential_native_presence_checks'
}

// The complete fixed check set, in order; a subset never claims complete selected-scope evidence.
const NAMES: readonly RestartIndicatorName[] = [
  'component_servicing',
  'windows_update',
  'delayed_file_operations',
]
// Fixed method labels. The native locations belong only in developer guidance.
const LABELS: Record<RestartIndicatorName, string> = {
  component_servicing: 'Component servicing restart key (fixed registry key presence)',
  windows_update: 'Windows Update restart key (fixed registry key presence)',
  delayed_file_operations:
    'Delayed file operation registry value (value presence only; type and contents not examined)',
}
// Fixed backend issue texts; a wire message must agree with its typed code.
const issueMessages: Record<string, string> = {
  platform_unsupported: 'Native Windows metrics are unavailable on this platform.',
  source_unavailable: 'The configured source could not be read.',
  restart_indicator_access_denied:
    'The agent account was denied read access to this fixed restart indicator; its state is unknown.',
  invalid_restart_indicator_sample: 'The native restart indicator result is invalid.',
}
const hostRestartError = 'The host restart indicator evidence could not be verified.'

function record(value: unknown, refuse: () => never): Record<string, unknown> {
  return value !== null && typeof value === 'object' && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : refuse()
}

function fixedIssues(value: unknown, refuse: () => never) {
  if (!Array.isArray(value) || value.length > 16) refuse()
  return value.map((issue) => {
    const entry = record(issue, refuse)
    const code =
      typeof entry.code === 'string' && Object.hasOwn(issueMessages, entry.code)
        ? entry.code
        : refuse()
    if (entry.message !== issueMessages[code]) refuse()
    return { code, message: issueMessages[code] }
  })
}

function observation(
  value: unknown,
  expected: RestartIndicatorName,
  refuse: () => never,
): RestartIndicatorObservation {
  const item = record(value, refuse)
  if (
    item.indicator !== expected ||
    (item.state !== 'observed' && item.state !== 'not_observed' && item.state !== 'unknown')
  )
    refuse()
  const issues = fixedIssues(item.issues, refuse)
  const known = item.state !== 'unknown'
  if (
    known
      ? item.completeness !== 'complete' || issues.length !== 0
      : item.completeness !== 'unavailable' || issues.length !== 1
  )
    refuse()
  return {
    completeness: known ? 'complete' : 'unavailable',
    issues,
    indicator: expected,
    state: item.state as RestartIndicatorState,
  }
}

/**
 * Copies only allowlisted fields. Absent or null is unreported: it does not establish
 * that the agent reader is disabled, and it never means "not observed".
 */
export function restartIndicators(value: unknown, refuse: () => never): RestartIndicators | null {
  if (value === undefined || value === null) return null
  const item = record(value, refuse)
  const entries: unknown[] = Array.isArray(item.indicators) ? item.indicators : refuse()
  if (
    item.scope !== 'agent_host_fixed_local_registry' ||
    item.coverage !== 'selected_indicators_only' ||
    item.presence_semantics !== 'sequential_native_presence_checks' ||
    entries.length !== NAMES.length ||
    fixedIssues(item.issues, refuse).length !== 0
  )
    refuse()
  const indicators = NAMES.map((name, index) => observation(entries[index], name, refuse))
  const known = indicators.filter((indicator) => indicator.state !== 'unknown').length
  // Recomputed: unknown is never a negative or a known state.
  const completeness =
    known === indicators.length ? 'complete' : known === 0 ? 'unavailable' : 'partial'
  if (item.completeness !== completeness) refuse()
  return {
    completeness,
    issues: [],
    indicators,
    scope: 'agent_host_fixed_local_registry',
    coverage: 'selected_indicators_only',
    presence_semantics: 'sequential_native_presence_checks',
  }
}

export function verifyHostRestartIndicators(result: HostMetrics): HostMetrics {
  const windows = result.telemetry?.windows
  if (!result.telemetry || !windows) return result
  const refuse = (): never => {
    throw new Error(hostRestartError)
  }
  return {
    ...result,
    telemetry: {
      ...result.telemetry,
      windows: {
        ...windows,
        restart_indicators: restartIndicators(windows.restart_indicators, refuse),
      },
    },
  }
}

export function restartIndicatorLabel(name: RestartIndicatorName): string {
  return LABELS[name]
}

/** Neutral state text: observed is evidence of presence, not a restart instruction. */
export function restartStateText(item: RestartIndicatorObservation): string {
  if (item.state === 'observed') return 'Observed: present at its fixed location in this read'
  if (item.state === 'not_observed') return 'Not observed at its fixed location in this read'
  return `Unknown: ${item.issues.map((issue) => issue.message).join(' ')}`
}
