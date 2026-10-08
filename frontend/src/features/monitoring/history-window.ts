import type { HistoryResolution } from '../../api/usage-history.ts'

export function historyWindow(resolution: HistoryResolution, days: number, ending: string) {
  if (!Number.isInteger(days) || days < 1 || days > (resolution === 'hourly' ? 90 : 7)) return null
  if (!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/.test(ending)) return null
  const parsed = new Date(`${ending}:00Z`).getTime()
  if (!Number.isFinite(parsed)) return null
  const width = (resolution === 'hourly' ? 60 : 5) * 60_000
  const end = Math.floor(parsed / width) * width
  return {
    from_time: new Date(end - days * 86_400_000).toISOString(),
    to_time: new Date(end).toISOString(),
  }
}

export function utcField(now = new Date()) {
  return now.toISOString().slice(0, 16)
}
