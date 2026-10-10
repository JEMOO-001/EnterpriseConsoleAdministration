import { comparisonHour } from './comparison-hour.ts'

export function logContextHour(field: string, now = new Date()): string | null {
  const hour = comparisonHour(field, now)
  return hour !== null && new Date(hour).getTime() >= now.getTime() - 90 * 86_400_000 ? hour : null
}
