import type {
  HourEvidenceInterval,
  HourEvidencePoint,
  HourEvidenceRows,
} from './hour-evidence-rows.ts'

export type HourTimelineLane = HourEvidencePoint['lane']
export const hourTimelineLanes = [
  {
    key: 'server_log',
    label: 'Server warnings & errors',
    axis: 'Native Server event time; service association unknown',
  },
  {
    key: 'metric_capture',
    label: 'Saved metric captures',
    axis: 'Console capture time; native sample time is separate',
  },
  {
    key: 'console_audit',
    label: 'My Console action records',
    axis: 'Console audit recording time; a settings change is not established',
  },
] as const

const slotMilliseconds = 5 * 60 * 1000
export interface HourTimelineSlot {
  index: number
  start: string
  end: string
  counts: Record<HourTimelineLane, number>
}
export interface HourTimeline {
  slots: HourTimelineSlot[]
  counts: Record<HourTimelineLane, number>
}
const emptyCounts = (): Record<HourTimelineLane, number> => ({
  server_log: 0,
  metric_capture: 0,
  console_audit: 0,
})

export const timelineClock = (value: string) => value.slice(11, 16)
export const timelineSlotLabel = (slot: HourTimelineSlot) =>
  `${timelineClock(slot.start)}–${timelineClock(slot.end)} UTC`

export function hourAverageLabel(interval: HourEvidenceInterval | null): string {
  if (interval === null) return 'Average not verified'
  return interval.eligible && interval.value_seconds !== null
    ? `${interval.value_seconds.toLocaleString('en-US', { maximumSignificantDigits: 8 })} s`
    : 'No eligible retained average'
}

export function emptyHourTimelineMessage(
  rows: HourEvidenceRows,
  lanes: readonly HourTimelineLane[],
  slot: number | null,
): string {
  if (rows.points.length === 0)
    return 'No verified reported-time records were returned. Evidence coverage remains unknown.'
  if (lanes.length === 0)
    return 'All evidence types are hidden. Enable a type above to browse its returned records.'
  if (slot === null)
    return 'The enabled evidence types returned no records for this hour. Enable another type. Missing records do not establish normal operation.'
  return 'No returned records match this window. Try another marked window or show the whole hour. Missing records do not establish normal operation.'
}

function slotIndex(point: HourEvidencePoint, hourStart: string): number {
  // Input is the validated half-open HourEvidenceRows projection. Millisecond
  // truncation cannot move a point across an exactly aligned five-minute edge.
  return Math.floor((Date.parse(point.at) - Date.parse(hourStart)) / slotMilliseconds)
}

/** Presentation only: never pass raw endpoint responses instead of validated rows. */
export function buildHourTimeline(rows: HourEvidenceRows): HourTimeline {
  const start = Date.parse(rows.hour_start)
  const slots = Array.from({ length: 12 }, (_, index) => ({
    index,
    start: new Date(start + index * slotMilliseconds).toISOString(),
    end: new Date(start + (index + 1) * slotMilliseconds).toISOString(),
    counts: emptyCounts(),
  }))
  const counts = emptyCounts()
  for (const point of rows.points) {
    slots[slotIndex(point, rows.hour_start)].counts[point.lane] += 1
    counts[point.lane] += 1
  }
  return { slots, counts }
}

export function selectHourTimelinePoints(
  rows: HourEvidenceRows,
  lanes: readonly HourTimelineLane[],
  slot: number | null,
): HourEvidencePoint[] {
  // Keep the original microsecond ordering, UTC text, exact metric values and
  // sample metadata. Slot selection always uses the lane's reported-time axis.
  return rows.points.filter(
    (point) =>
      lanes.includes(point.lane) && (slot === null || slotIndex(point, rows.hour_start) === slot),
  )
}
