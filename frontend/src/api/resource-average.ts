/** Selected-hour average evidence; values already use the retained request weights. */
export const resourceAverageReasons = [
  'eligible',
  'not_retained',
  'invalid_retained_evidence',
  'incomplete_hour',
  'invalid_interval',
  'invalid_capture_time',
  'unverified_unit',
  'invalid_value',
] as const
export interface ResourceAverageHour {
  metric: 'RequestAvgResponseTime'
  unit: 'seconds'
  aggregation: 'request_weighted_mean'
  start_at: string
  end_at: string
  observed_at: string | null
  value_seconds: number | null
  eligible: boolean
  reason: (typeof resourceAverageReasons)[number]
}
function refuse(): never {
  throw new Error('The selected resource average could not be verified.')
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

export function projectResourceAverage(
  value: unknown,
  hour: string,
  checkedAt: string,
): ResourceAverageHour | null {
  if (value === null || value === undefined) return null
  if (typeof value !== 'object' || Array.isArray(value)) refuse()
  const item = value as Record<string, unknown>
  const start = utc(item.start_at)
  const end = utc(item.end_at)
  const checked = utc(checkedAt)
  const observed = item.observed_at === null ? null : utc(item.observed_at)
  if (
    start.micros !== utc(hour).micros ||
    end.micros !== start.micros + 3_600_000_000n ||
    end.micros > checked.micros ||
    (observed !== null && (observed.micros < end.micros || observed.micros > checked.micros)) ||
    item.metric !== 'RequestAvgResponseTime' ||
    item.unit !== 'seconds' ||
    item.aggregation !== 'request_weighted_mean' ||
    typeof item.eligible !== 'boolean' ||
    !resourceAverageReasons.includes(item.reason as ResourceAverageHour['reason']) ||
    item.eligible !== (item.reason === 'eligible')
  )
    refuse()
  if (item.eligible) {
    if (
      typeof item.value_seconds !== 'number' ||
      !Number.isFinite(item.value_seconds) ||
      item.value_seconds < 0 ||
      item.value_seconds > 10 ** 15 ||
      observed === null
    )
      refuse()
  } else if (
    item.value_seconds !== null ||
    (observed !== null && item.reason !== 'incomplete_hour')
  )
    refuse()
  return {
    metric: 'RequestAvgResponseTime',
    unit: 'seconds',
    aggregation: 'request_weighted_mean',
    start_at: start.text,
    end_at: end.text,
    observed_at: observed?.text ?? null,
    value_seconds: item.value_seconds as number | null,
    eligible: item.eligible,
    reason: item.reason as ResourceAverageHour['reason'],
  }
}
