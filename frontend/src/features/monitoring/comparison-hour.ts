const HOUR = 3_600_000

export function latestCompletedHour(now = new Date()) {
  return new Date(Math.floor(now.getTime() / HOUR) * HOUR - HOUR).toISOString().slice(0, 16)
}

export function comparisonHour(field: string, now = new Date()): string | null {
  if (!/^\d{4}-\d{2}-\d{2}T\d{2}:00$/.test(field)) return null
  const parsed = new Date(`${field}:00Z`)
  if (!Number.isFinite(parsed.getTime()) || parsed.toISOString().slice(0, 16) !== field) return null
  if (parsed.getUTCFullYear() < 2 || parsed.getTime() + HOUR > now.getTime()) return null
  return parsed.toISOString()
}
