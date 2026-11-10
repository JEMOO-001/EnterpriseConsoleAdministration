import { comparisonHour } from './comparison-hour.ts'

export function metricCaptureHour(field: string, now = new Date()): string | null {
  const hour = comparisonHour(field, now)
  return hour !== null && Date.parse(hour) >= now.getTime() - 14 * 86_400_000 ? hour : null
}
