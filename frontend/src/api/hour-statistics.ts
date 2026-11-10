/** Rendered-field allowlist for the existing selected-hour context response. */
export const hourStatisticDefinitions = [
  { metric: 'RequestCount', label: 'Requests', unit: 'requests', aggregation: 'sum' },
  { metric: 'RequestsFailed', label: 'Failed requests', unit: 'requests', aggregation: 'sum' },
  { metric: 'RequestsTimedOut', label: 'Timed-out requests', unit: 'requests', aggregation: 'sum' },
  {
    metric: 'RequestMaxResponseTime',
    label: 'Maximum response time',
    unit: 'seconds',
    aggregation: 'maximum',
  },
  {
    metric: 'ServiceRunningInstancesMax',
    label: 'Sampled maximum running instances',
    unit: 'instances',
    aggregation: 'maximum',
  },
] as const

export type HourStatisticMetric = (typeof hourStatisticDefinitions)[number]['metric']
export type HourStatisticState =
  'complete' | 'partial' | 'not_retained' | 'invalid_evidence' | 'not_currently_visible'
export interface HourStatistic {
  metric: HourStatisticMetric
  unit: 'requests' | 'seconds' | 'instances'
  aggregation: 'sum' | 'maximum'
  state: HourStatisticState
  value: number | null
  covered_seconds: number | null
  native_slices: number | null
  missing_slices: number | null
  excluded_slices: number | null
  limitations: string[]
  observed_at: string | null
}
export interface UsageHourStatistics {
  source: string
  report_ref: string
  resource_ref: string
  hour_start: string
  hour_end: string
  source_checked_at: string
  checked_at: string
  continuity: 'unknown'
  items: HourStatistic[]
}
const limitations = [
  'no_native_slices',
  'unknown_slice_start',
  'interval_crosses_bucket',
  'overlapping_native_intervals',
  'missing_native_value',
  'incomplete_native_report',
  'uncovered_bucket_time',
  'request_count_weight_missing',
  'zero_request_count_weight',
  'numeric_bound_exceeded',
  'ambiguous_retained_bucket',
] as const
const states: HourStatisticState[] = [
  'complete',
  'partial',
  'not_retained',
  'invalid_evidence',
  'not_currently_visible',
]

function refuse(): never {
  throw new Error('The selected-hour statistics could not be verified.')
}
function object(value: unknown): Record<string, unknown> {
  return value !== null && typeof value === 'object' && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : refuse()
}
function utc(value: unknown): { text: string; micros: bigint } {
  if (typeof value !== 'string') refuse()
  const match = /^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})(?:\.(\d{1,6}))?(?:Z|[+-]00:00)$/.exec(value)
  if (!match) refuse()
  const milliseconds = Date.parse(`${match[1]}Z`)
  if (
    !Number.isFinite(milliseconds) ||
    new Date(milliseconds).toISOString().slice(0, 19) !== match[1]
  )
    refuse()
  return {
    text: value,
    micros: BigInt(milliseconds) * 1000n + BigInt((match[2] ?? '').padEnd(6, '0')),
  }
}
function number(value: unknown, maximum: number, integer = false): number {
  return typeof value === 'number' &&
    Number.isFinite(value) &&
    value >= 0 &&
    value <= maximum &&
    (!integer || Number.isInteger(value))
    ? value
    : refuse()
}

export function projectHourStatistics(
  value: unknown,
  expected: { source: string; report_ref: string; resource_ref: string; hour_start: string },
  sourceCheckedAt: string,
  contextCheckedAt: string,
): UsageHourStatistics {
  const report = object(value)
  const start = utc(expected.hour_start).micros
  const end = start + 3_600_000_000n
  const sourceAt = utc(report.source_checked_at)
  const readAt = utc(report.checked_at)
  if (
    report.source !== expected.source ||
    report.report_ref !== expected.report_ref ||
    report.resource_ref !== expected.resource_ref ||
    report.continuity !== 'unknown' ||
    utc(report.hour_start).micros !== start ||
    utc(report.hour_end).micros !== end ||
    sourceAt.micros !== utc(sourceCheckedAt).micros ||
    sourceAt.micros < end ||
    readAt.micros < sourceAt.micros ||
    readAt.micros > utc(contextCheckedAt).micros ||
    !Array.isArray(report.items) ||
    report.items.length !== hourStatisticDefinitions.length
  )
    refuse()
  const items = report.items.map((raw, index): HourStatistic => {
    const item = object(raw)
    const definition = hourStatisticDefinitions[index]
    if (
      item.metric !== definition.metric ||
      item.unit !== definition.unit ||
      item.aggregation !== definition.aggregation ||
      !states.includes(item.state as HourStatisticState) ||
      !Array.isArray(item.limitations) ||
      item.limitations.length > limitations.length ||
      new Set(item.limitations).size !== item.limitations.length ||
      item.limitations.some((code) => !limitations.includes(code as (typeof limitations)[number]))
    )
      refuse()
    const state = item.state as HourStatisticState
    const known = state === 'complete' || state === 'partial'
    const value =
      item.value === null ? null : number(item.value, 10 ** 15, definition.unit !== 'seconds')
    if (!known) {
      if (
        value !== null ||
        item.covered_seconds !== null ||
        item.native_slices !== null ||
        item.missing_slices !== null ||
        item.excluded_slices !== null ||
        item.observed_at !== null ||
        item.limitations.length !== 0
      )
        refuse()
      return {
        metric: definition.metric,
        unit: definition.unit,
        aggregation: definition.aggregation,
        state,
        value: null,
        covered_seconds: null,
        native_slices: null,
        missing_slices: null,
        excluded_slices: null,
        observed_at: null,
        limitations: [],
      }
    }
    const covered = number(item.covered_seconds, 3600)
    const native = number(item.native_slices, 50000, true)
    const missing = number(item.missing_slices, 50000, true)
    const excluded = number(item.excluded_slices, 50000, true)
    const observed = utc(item.observed_at)
    if (observed.micros < end || observed.micros > readAt.micros) refuse()
    if (
      missing > native ||
      excluded > native ||
      (value !== null && covered === 0) ||
      ((covered > 0 || value !== null) && (native === missing || native === excluded)) ||
      (value !== null &&
        item.limitations.some((code) =>
          ['numeric_bound_exceeded', 'ambiguous_retained_bucket'].includes(code as string),
        )) ||
      item.limitations.includes('no_native_slices') !== (native === 0) ||
      item.limitations.includes('missing_native_value') !== missing > 0 ||
      item.limitations.includes('uncovered_bucket_time') !== (native > 0 && covered < 3600) ||
      item.limitations.some((code) =>
        ['request_count_weight_missing', 'zero_request_count_weight'].includes(code as string),
      )
    )
      refuse()
    const complete =
      value !== null &&
      covered === 3600 &&
      native > 0 &&
      missing === 0 &&
      excluded === 0 &&
      item.limitations.length === 0
    if ((state === 'complete') !== complete) refuse()
    return {
      metric: definition.metric,
      unit: definition.unit,
      aggregation: definition.aggregation,
      state,
      value,
      covered_seconds: covered,
      native_slices: native,
      missing_slices: missing,
      excluded_slices: excluded,
      observed_at: observed.text,
      limitations: [...item.limitations] as string[],
    }
  })
  return {
    source: expected.source,
    report_ref: expected.report_ref,
    resource_ref: expected.resource_ref,
    hour_start: utc(report.hour_start).text,
    hour_end: utc(report.hour_end).text,
    source_checked_at: sourceAt.text,
    checked_at: readAt.text,
    continuity: 'unknown',
    items,
  }
}
