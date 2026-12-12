import type { Probe } from './alerts.ts'

/** A response that does not match its bounded private record; the message is this app's own. */
export class RefusedResponse extends Error {
  constructor() {
    super('The local alert response does not match its bounded private record.')
    this.name = 'RefusedResponse'
  }
}
export const refused = () => new RefusedResponse()
// Durations in microseconds, the unit instant() returns (milliseconds * 1000
// plus the microsecond fraction). Named so a reader never has to reverse-engineer
// the unit from a bare bigint literal.
export const PREVIEW_LIFETIME_US = 120_000_000n // 120 s: one saved preview lives 120 s
export const ONE_MINUTE_US = 60_000_000n
export const THIRTY_MINUTES_US = 1_800_000_000n
export const ONE_DAY_US = 86_400_000_000n
export const SEVEN_DAYS_US = 604_800_000_000n
export function object(value: unknown): Record<string, unknown> {
  if (!value || typeof value !== 'object' || Array.isArray(value)) throw refused()
  // Sound: the guard above proves value is a non-array object; the cast only
  // narrows unknown to a record.
  return value as Record<string, unknown>
}
export function id(value: unknown): string {
  if (typeof value !== 'string' || !/^[0-9a-f]{32}$/.test(value)) throw refused()
  return value
}
export function integer(value: unknown, min: number, max: number): number {
  if (typeof value !== 'number' || !Number.isInteger(value) || value < min || value > max)
    throw refused()
  return value
}
export function probe(value: unknown): Probe {
  if (value !== 'portal' && value !== 'sharing') throw refused()
  return value
}
// Call only after the UTC calendar/precision boundary below has validated the text.
export function instant(value: string): bigint {
  const fraction = /\.(\d{1,6})/.exec(value)?.[1] ?? ''
  return BigInt(Date.parse(value.slice(0, 19) + 'Z')) * 1000n + BigInt(fraction.padEnd(6, '0'))
}
export function time(value: unknown): string {
  if (typeof value !== 'string') throw refused()
  const match = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})(?:\.\d{1,6})?(?:Z|\+00:00)$/.exec(
    value,
  )
  if (!match) throw refused()
  const parsed = new Date(value)
  const parts = [
    parsed.getUTCFullYear(),
    parsed.getUTCMonth() + 1,
    parsed.getUTCDate(),
    parsed.getUTCHours(),
    parsed.getUTCMinutes(),
    parsed.getUTCSeconds(),
  ]
  if (
    !Number.isFinite(parsed.getTime()) ||
    parts.some((part, index) => part !== Number(match[index + 1]))
  )
    throw refused()
  return value
}
