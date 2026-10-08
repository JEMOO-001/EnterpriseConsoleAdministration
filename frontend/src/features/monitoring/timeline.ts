import type { UsagePoint } from '../../api/monitoring.ts'

export function timeline(points: UsagePoint[]) {
  const timed = points.map((point) => ({ ...point, time: Date.parse(point.end_at) }))
  const valid = timed.filter(
    (point) =>
      Number.isFinite(point.time) &&
      point.value !== null &&
      Number.isFinite(point.value) &&
      point.value >= 0,
  )
  if (!valid.length) return null
  const first = timed[0]?.time
  const last = timed.at(-1)?.time
  if (!Number.isFinite(first) || !Number.isFinite(last)) return null
  const upper = Math.max(1, ...valid.map((point) => point.value!))
  const span = Math.max(1, last! - first!)
  const segments: { x: number; y: number }[][] = []
  let segment: { x: number; y: number }[] = []
  for (const point of timed) {
    if (
      point.value === null ||
      !Number.isFinite(point.value) ||
      point.value < 0 ||
      !Number.isFinite(point.time)
    ) {
      if (segment.length) segments.push(segment)
      segment = []
    } else
      segment.push({
        x: 50 + ((point.time - first!) / span) * 630,
        y: 175 - (point.value / upper) * 145,
      })
  }
  if (segment.length) segments.push(segment)
  return { segments, upper, first: points[0].end_at, last: points.at(-1)!.end_at }
}
