import type { Probe } from './alerts.ts'

export const refused = () =>
  new Error('The local alert response does not match its bounded private record.')
export function object(value: unknown): Record<string, unknown> {
  if (!value || typeof value !== 'object' || Array.isArray(value)) throw refused()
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
