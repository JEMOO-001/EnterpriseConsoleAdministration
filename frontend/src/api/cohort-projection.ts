import {
  cohortVersion,
  type CohortBaseline,
  type CohortQuery,
  type CohortReason,
  type CohortReport,
} from './cohort-types.ts'

export const invalidCohort = 'The Console could not verify the selected query comparison evidence.'
export const validCohortAlias = (value: string) => /^[a-z][a-z0-9_-]{0,47}$/.test(value)
export const validCohortTrace = (value: string) => /^[a-f0-9]{32}$/.test(value)

function refuse(): never {
  throw new Error(invalidCohort)
}

export function cohortObject(value: unknown): Record<string, unknown> {
  return value !== null && typeof value === 'object' && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : refuse()
}

function utc(value: unknown): string {
  if (typeof value !== 'string') refuse()
  const match = /^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})(?:\.(\d{1,6}))?(?:Z|[+-]00:00)$/.exec(value)
  const time = Date.parse(value)
  if (
    !match ||
    Number(match[1].slice(0, 4)) < 1 ||
    !Number.isFinite(time) ||
    new Date(time).toISOString().slice(0, 19) !== match[1]
  )
    refuse()
  return value
}

function micros(value: string): bigint {
  const match = /^(.*?)(?:\.(\d{1,6}))?(?:Z|[+-]00:00)$/.exec(value)!
  return BigInt(Date.parse(`${match[1]}Z`)) * 1000n + BigInt((match[2] ?? '').padEnd(6, '0'))
}

function milliseconds(value: unknown, signed = false): string {
  if (
    typeof value !== 'string' ||
    !(signed ? /^-?(0|[1-9][0-9]{0,4})(?:\.5)?$/ : /^(0|[1-9][0-9]{0,4})(?:\.5)?$/).test(value) ||
    value === '-0' ||
    Math.abs(Number(value)) > 90000
  )
    refuse()
  return value
}

export function projectCohortQuery(value: unknown, probe: string, source: string): CohortQuery {
  const body = cohortObject(value)
  if (
    body.probe !== probe ||
    body.source !== source ||
    body.version !== cohortVersion ||
    (body.status !== 'completed' && body.status !== 'failed')
  )
    refuse()
  if (
    body.duration_ms !== null &&
    (typeof body.duration_ms !== 'string' ||
      !/^(0|[1-9][0-9]{0,4})$/.test(body.duration_ms) ||
      Number(body.duration_ms) > 90000)
  )
    refuse()
  if (
    body.http_status !== null &&
    (typeof body.http_status !== 'number' ||
      !Number.isInteger(body.http_status) ||
      body.http_status < 100 ||
      body.http_status > 599)
  )
    refuse()
  if (
    body.status === 'completed'
      ? body.returned_count !== 0 ||
        body.error_class !== null ||
        body.arcgis_code !== null ||
        (body.http_status !== null && (body.http_status < 200 || body.http_status >= 300))
      : body.returned_count !== null || typeof body.error_class !== 'string'
  )
    refuse()
  return {
    probe,
    source,
    version: cohortVersion,
    status: body.status,
    checked_at: utc(body.checked_at),
    duration_ms: body.duration_ms,
    http_status: body.http_status,
    returned_count: body.status === 'completed' ? 0 : null,
  }
}

function baseline(value: unknown, selected: CohortQuery | null, startedAt: string): CohortBaseline {
  const body = cohortObject(value)
  if (
    (body.status !== 'available' && body.status !== 'unavailable') ||
    ![
      'available',
      'insufficient_history',
      'selected_ineligible',
      'pending',
      'capture_missing',
    ].includes(String(body.reason)) ||
    typeof body.reason !== 'string' ||
    typeof body.sample_count !== 'number' ||
    !Number.isInteger(body.sample_count) ||
    body.sample_count < 0 ||
    body.sample_count > 50 ||
    body.minimum_samples !== 5 ||
    body.maximum_samples !== 50
  )
    refuse()
  const available = body.status === 'available'
  if (
    available !== (body.reason === 'available') ||
    (available &&
      (body.sample_count < 5 ||
        selected?.duration_ms === null ||
        !selected ||
        selected.status !== 'completed'))
  )
    refuse()
  if (!available && (body.median_duration_ms !== null || body.difference_ms !== null)) refuse()
  if (body.reason === 'insufficient_history' && body.sample_count >= 5) refuse()
  if (
    body.reason !== 'available' &&
    body.reason !== 'insufficient_history' &&
    body.sample_count !== 0
  )
    refuse()
  const oldest = body.oldest_sample_at === null ? null : utc(body.oldest_sample_at)
  const newest = body.newest_sample_at === null ? null : utc(body.newest_sample_at)
  if (
    body.sample_count === 0
      ? oldest !== null || newest !== null
      : oldest === null ||
        newest === null ||
        micros(oldest) > micros(newest) ||
        micros(newest) >= micros(startedAt)
  )
    refuse()
  const median = available ? milliseconds(body.median_duration_ms) : null
  const difference = available ? milliseconds(body.difference_ms, true) : null
  if (
    available &&
    Number(difference) * 2 !== Number(selected!.duration_ms) * 2 - Number(median) * 2
  )
    refuse()
  return {
    status: body.status,
    reason: body.reason as CohortBaseline['reason'],
    sample_count: body.sample_count,
    minimum_samples: 5,
    maximum_samples: 50,
    median_duration_ms: median,
    difference_ms: difference,
    oldest_sample_at: oldest,
    newest_sample_at: newest,
  }
}

export function projectCohortReport(
  value: unknown,
  trace: string,
  probe: string,
  source: string,
): CohortReport {
  const body = cohortObject(value)
  const reasons: CohortReason[] = [
    'pending',
    'admitted',
    'observation_unavailable',
    'observations_changed',
    'query_failed',
    'clock_changed',
    'overlap',
    'superseded',
    'trace_not_successful',
    'capture_missing',
    'predecessor_gap',
  ]
  if (
    body.trace_id !== trace ||
    body.probe !== probe ||
    body.source !== source ||
    body.version !== cohortVersion ||
    body.basis !== 'sampled_registration_lifecycle_layer_agreement' ||
    body.physical_continuity !== 'not_established' ||
    (body.eligibility !== 'eligible' &&
      body.eligibility !== 'ineligible' &&
      body.eligibility !== 'pending') ||
    !reasons.includes(body.reason as CohortReason)
  )
    refuse()
  const query = body.query === null ? null : projectCohortQuery(body.query, probe, source)
  const started = utc(body.started_at)
  const completed = body.completed_at === null ? null : utc(body.completed_at)
  const comparison = baseline(body.baseline, query, started)
  if (
    (body.eligibility === 'pending') !== (body.reason === 'pending') ||
    (body.eligibility === 'eligible') !== (body.reason === 'admitted')
  )
    refuse()
  if (
    body.eligibility === 'pending'
      ? completed !== null || comparison.reason !== 'pending'
      : completed === null
  )
    refuse()
  if (body.eligibility === 'eligible') {
    if (
      !query ||
      query.status !== 'completed' ||
      query.duration_ms === null ||
      micros(query.checked_at) < micros(started) ||
      micros(query.checked_at) > micros(completed!) ||
      (comparison.reason !== 'available' && comparison.reason !== 'insufficient_history')
    )
      refuse()
  } else if (comparison.status === 'available') refuse()
  return {
    trace_id: trace,
    probe,
    source,
    version: cohortVersion,
    query,
    started_at: started,
    completed_at: completed,
    eligibility: body.eligibility,
    reason: body.reason as CohortReason,
    baseline: comparison,
    basis: 'sampled_registration_lifecycle_layer_agreement',
    physical_continuity: 'not_established',
  }
}
