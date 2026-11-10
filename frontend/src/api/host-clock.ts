import type { HostMetrics } from './hosts'

export type HostClockReason =
  | 'no_validated_response'
  | 'console_capture_failed'
  | 'not_reported_by_agent'
  | 'clock_response_invalid'
  | 'console_timing_incoherent'
  | 'reported_time_out_of_range'
export type NativeSampleState = 'accepted' | 'outside_freshness_bounds'

export type HostClockObservation =
  | {
      outcome: 'unknown'
      reason: HostClockReason
      native_sample: NativeSampleState | null
    }
  | {
      outcome: 'bounded'
      native_sample: NativeSampleState
      agent_responded_at: string
      console_sent_at: string
      console_received_at: string
      console_elapsed_us: number
      difference_lower_us: number
      difference_upper_us: number
    }

// Admission policies mirrored from the backend; they are not clock accuracy or resolution.
export const MAX_TIMING_DISAGREEMENT_US = 50_000
export const MAX_BRACKET_US = 60_000_000
export const MAX_POST_RECEIPT_US = 60_000_000
const FIXED = {
  unit: 'microseconds',
  reference: 'console_utc_clock',
  difference_semantics: 'agent_response_stamp_minus_console_request_bracket',
  interpretation:
    'The interval compares one agent response stamp, bound to this request by a fresh nonce, with ' +
    'Console UTC clock readings taken before sending and after receiving the complete response. ' +
    'It assumes both clocks were stable during the exchange and takes reported times at face value; ' +
    "clock accuracy and resolution, gradual slew, small or compensating steps and the agent's honesty " +
    'are not verified. It is not NTP synchronization and establishes no drift, stability, health, ' +
    'token-error or cause.',
} as const
const VALUE_KEYS = [
  'agent_responded_at',
  'console_sent_at',
  'console_received_at',
  'console_elapsed_us',
  'difference_lower_us',
  'difference_upper_us',
] as const
const REASONS: readonly HostClockReason[] = [
  'no_validated_response',
  'console_capture_failed',
  'not_reported_by_agent',
  'clock_response_invalid',
  'console_timing_incoherent',
  'reported_time_out_of_range',
]
const SAMPLES: readonly NativeSampleState[] = ['accepted', 'outside_freshness_bounds']
const hostClockError = 'The host clock comparison could not be verified.'

function record(value: unknown, refuse: () => never): Record<string, unknown> {
  return value !== null && typeof value === 'object' && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : refuse()
}

const CANONICAL = /^([0-9]{4})-([0-9]{2})-([0-9]{2})T([0-9]{2}):([0-9]{2}):([0-9]{2})\.([0-9]{6})Z$/
const ISO =
  /^([0-9]{4})-([0-9]{2})-([0-9]{2})T([0-9]{2}):([0-9]{2}):([0-9]{2})(?:\.([0-9]{1,6}))?(Z|[+-][0-9]{2}:[0-9]{2})$/

function calendarMicros(parts: string[], fraction: string, refuse: () => never): bigint {
  const [year, month, day, hour, minute, second] = parts.map(Number)
  const date = new Date(0)
  date.setUTCFullYear(year, month - 1, day)
  date.setUTCHours(hour, minute, second, 0)
  if (
    year < 1 ||
    date.getUTCFullYear() !== year ||
    date.getUTCMonth() !== month - 1 ||
    date.getUTCDate() !== day ||
    date.getUTCHours() !== hour ||
    date.getUTCMinutes() !== minute ||
    date.getUTCSeconds() !== second
  )
    refuse()
  return BigInt(date.getTime()) * 1000n + BigInt(fraction.padEnd(6, '0'))
}

/** Exact microseconds since the Unix epoch from the fixed six-digit UTC clock text. */
export function clockMicros(value: unknown, refuse: () => never): bigint {
  const match = typeof value === 'string' ? CANONICAL.exec(value) : null
  if (!match) refuse()
  return calendarMicros(match.slice(1, 7), match[7], refuse)
}

/** Exact microseconds from a backend ISO timestamp (optional fraction, Z or offset). */
export function isoMicros(value: unknown, refuse: () => never): bigint {
  const match = typeof value === 'string' ? ISO.exec(value) : null
  if (!match) refuse()
  const local = calendarMicros(match.slice(1, 7), match[7] ?? '', refuse)
  if (match[8] === 'Z') return local
  const sign = match[8].startsWith('-') ? -1n : 1n
  const [hours, minutes] = match[8].slice(1).split(':').map(Number)
  if (hours > 23 || minutes > 59) refuse()
  return local - sign * BigInt(hours * 60 + minutes) * 60_000_000n
}

function safeInteger(value: unknown, minimum: number, maximum: number, refuse: () => never) {
  return typeof value === 'number' &&
    Number.isSafeInteger(value) &&
    value >= minimum &&
    value <= maximum
    ? value
    : refuse()
}

const absolute = (value: bigint) => (value < 0n ? -value : value)

/**
 * Copies only allowlisted fields. Absent or null was not recorded (earlier results and
 * snapshots) and is never filled in. Both bound positions are recomputed exactly.
 */
export function hostClock(value: unknown, refuse: () => never): HostClockObservation | null {
  if (value === undefined || value === null) return null
  const item = record(value, refuse)
  if (item.outcome === 'unknown') {
    const reason = REASONS.find((candidate) => candidate === item.reason) ?? refuse()
    const sample = item.native_sample ?? null
    if (
      (reason === 'no_validated_response'
        ? sample !== null
        : !SAMPLES.some((candidate) => candidate === sample)) ||
      VALUE_KEYS.some((key) => item[key] !== undefined && item[key] !== null) ||
      (Object.keys(FIXED) as (keyof typeof FIXED)[]).some(
        (key) => item[key] !== undefined && item[key] !== FIXED[key],
      )
    )
      refuse()
    return { outcome: 'unknown', reason, native_sample: sample as NativeSampleState | null }
  }
  if (item.outcome !== 'bounded') refuse()
  const sample = SAMPLES.find((candidate) => candidate === item.native_sample) ?? refuse()
  if (
    (item.reason !== undefined && item.reason !== null) ||
    (Object.keys(FIXED) as (keyof typeof FIXED)[]).some((key) => item[key] !== FIXED[key])
  )
    refuse()
  const agent = clockMicros(item.agent_responded_at, refuse)
  const sent = clockMicros(item.console_sent_at, refuse)
  const received = clockMicros(item.console_received_at, refuse)
  const elapsed = safeInteger(item.console_elapsed_us, 0, MAX_BRACKET_US, refuse)
  const lower = safeInteger(
    item.difference_lower_us,
    -Number.MAX_SAFE_INTEGER,
    Number.MAX_SAFE_INTEGER,
    refuse,
  )
  const upper = safeInteger(
    item.difference_upper_us,
    -Number.MAX_SAFE_INTEGER,
    Number.MAX_SAFE_INTEGER,
    refuse,
  )
  const wall = received - sent
  if (
    wall < 0n ||
    wall > BigInt(MAX_BRACKET_US) ||
    absolute(wall - BigInt(elapsed)) > BigInt(MAX_TIMING_DISAGREEMENT_US) ||
    BigInt(lower) !== agent - received ||
    BigInt(upper) !== agent - sent
  )
    refuse()
  return {
    outcome: 'bounded',
    native_sample: sample,
    agent_responded_at: item.agent_responded_at as string,
    console_sent_at: item.console_sent_at as string,
    console_received_at: item.console_received_at as string,
    console_elapsed_us: elapsed,
    difference_lower_us: lower,
    difference_upper_us: upper,
  }
}

/** Fields of a carrier that its clock observation must agree with. */
export interface ClockCarrier {
  checked_at: string
  sampled_at: string | null
  availability: HostMetrics['availability']
  complete: boolean
  native_present: boolean
}

/**
 * Invariants a carrier represents. `failure` is checked only where the carrier has it
 * (live and saved results); selected-hour captures carry no failure code.
 */
export function checkClockCarrier(
  clock: HostClockObservation,
  carrier: ClockCarrier,
  refuse: () => never,
  failure?: { value: string | null; native_checked_at: string | null },
): void {
  let consistent: boolean
  if (clock.outcome === 'unknown' && clock.reason === 'no_validated_response') {
    consistent =
      carrier.sampled_at === null &&
      !carrier.native_present &&
      (carrier.availability === 'setup_required' || carrier.availability === 'unavailable') &&
      !carrier.complete &&
      (failure === undefined || (failure.value !== null && failure.value !== 'SOURCES_DISABLED'))
  } else if (clock.native_sample === 'accepted') {
    consistent = carrier.sampled_at !== null
    if (consistent && failure !== undefined) {
      consistent =
        carrier.native_present &&
        failure.native_checked_at !== null &&
        isoMicros(carrier.sampled_at, refuse) === isoMicros(failure.native_checked_at, refuse) &&
        ((failure.value === null && carrier.availability !== 'setup_required') ||
          (failure.value === 'SOURCES_DISABLED' &&
            carrier.availability === 'setup_required' &&
            !carrier.complete))
    }
  } else {
    consistent =
      carrier.sampled_at === null &&
      !carrier.native_present &&
      carrier.availability === 'unavailable' &&
      !carrier.complete &&
      (failure === undefined || failure.value === 'INVALID_RESPONSE')
  }
  // Only complete evidence is "available"; every other availability is incomplete.
  consistent = consistent && carrier.complete === (carrier.availability === 'available')
  if (consistent && clock.outcome === 'bounded') {
    const afterReceipt =
      isoMicros(carrier.checked_at, refuse) - clockMicros(clock.console_received_at, refuse)
    consistent = afterReceipt >= 0n && afterReceipt <= BigInt(MAX_POST_RECEIPT_US)
  }
  if (!consistent) refuse()
}

export function verifyHostClock(result: HostMetrics): HostMetrics {
  const refuse = (): never => {
    throw new Error(hostClockError)
  }
  const clock = hostClock((result as { clock?: unknown }).clock, refuse)
  if (clock)
    checkClockCarrier(
      clock,
      {
        checked_at: result.checked_at,
        sampled_at: result.sampled_at,
        availability: result.availability,
        complete: result.complete,
        native_present: result.telemetry !== null,
      },
      refuse,
      { value: result.failure, native_checked_at: result.telemetry?.checked_at ?? null },
    )
  return { ...result, clock }
}

/** Exact milliseconds with three decimals; one microsecond never reads as zero. */
export function exactMilliseconds(microseconds: number): string {
  const magnitude = Math.abs(microseconds)
  const whole = Math.trunc(magnitude / 1000).toLocaleString('en-US')
  const fraction = String(magnitude % 1000).padStart(3, '0')
  return `${microseconds < 0 ? '−' : ''}${whole}.${fraction} ms`
}

const signed = (microseconds: number) =>
  microseconds > 0 ? `+${exactMilliseconds(microseconds)}` : exactMilliseconds(microseconds)

export function clockIntervalText(lower: number, upper: number): string {
  return `${signed(lower)} to ${signed(upper)}`
}

/** The zero wording follows the exact bounds, so no displayed interval contradicts it. */
export function clockDifferenceText(lower: number, upper: number): string {
  if (lower > 0)
    return `Agent clock reported ahead of this Console's clock by between ${exactMilliseconds(lower)} and ${exactMilliseconds(upper)}.`
  if (upper < 0)
    return `Agent clock reported behind this Console's clock by between ${exactMilliseconds(-upper)} and ${exactMilliseconds(-lower)}.`
  return `The interval includes zero (agent minus Console from ${clockIntervalText(lower, upper)}), so ahead, behind and equal cannot be distinguished from this exchange.`
}

export function clockReasonText(reason: HostClockReason): string {
  switch (reason) {
    case 'no_validated_response':
      return 'No strictly validated telemetry response was received, so no clock evidence from it is used.'
    case 'console_capture_failed':
      return 'This Console could not create a fresh request binding or read its own clocks for this exchange.'
    case 'not_reported_by_agent':
      return 'The agent returned no response clock stamp. It may not support the optional stamp; the reason is not established here.'
    case 'clock_response_invalid':
      return 'The agent clock stamp was incomplete, duplicated, malformed or not bound to this request, so it was not used.'
    case 'console_timing_incoherent':
      return "This Console's wall-clock and elapsed-time readings for the exchange fell outside the admission policy, so no interval is reported."
    case 'reported_time_out_of_range':
      return 'The agent stamp differs from the Console clock by more than this view represents exactly.'
  }
}

export function nativeSampleText(sample: NativeSampleState): string {
  return sample === 'accepted'
    ? 'Native metrics from this response passed the freshness checks.'
    : "Native metrics from this response were withheld: the agent's sample time was outside the accepted freshness window."
}

export function clockTimeText(value: string): string {
  return `${value.replace('T', ' ').replace('Z', '')} UTC`
}
