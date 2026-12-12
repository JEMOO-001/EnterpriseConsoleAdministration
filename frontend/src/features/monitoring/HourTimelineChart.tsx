import type { HourEvidenceRows } from './hour-evidence-rows'
import {
  hourTimelineLanes,
  hourAverageLabel,
  timelineClock,
  timelineSlotLabel,
  type HourTimeline,
  type HourTimelineLane,
} from './hour-timeline'

export function HourTimelineChart({
  rows,
  timeline,
  lanes,
  selectedSlot,
  onToggle,
  helpId,
}: {
  rows: HourEvidenceRows
  timeline: HourTimeline
  lanes: readonly HourTimelineLane[]
  selectedSlot: number | null
  onToggle: (index: number) => void
  helpId: string
}) {
  return (
    <div
      className="hour-timeline-scroll"
      role="region"
      tabIndex={0}
      aria-label="Five-minute evidence timeline"
      aria-describedby={helpId}
    >
      <div className="hour-timeline-chart">
        <div className="hour-timeline-axis" aria-hidden="true">
          {[rows.hour_start, ...[2, 5, 8, 11].map((index) => timeline.slots[index].end)].map(
            (time, index) => (
              <span key={`${index}-${time}`}>{timelineClock(time)}</span>
            ),
          )}
        </div>
        <div className="hour-timeline-label">
          <strong>Hourly average response time</strong>
          <span>One retained value for the whole hour</span>
        </div>
        <div className="hour-timeline-interval">{hourAverageLabel(rows.interval)}</div>
        {hourTimelineLanes
          .filter((lane) => lanes.includes(lane.key))
          .map((lane) => (
            <div className="hour-timeline-lane" key={lane.key}>
              <div className="hour-timeline-label">
                <strong>{lane.label}</strong>
                <span>{lane.axis}</span>
              </div>
              <div className="hour-timeline-slots">
                {timeline.slots.map((slot) => {
                  const count = slot.counts[lane.key]
                  return count ? (
                    <button
                      key={slot.index}
                      type="button"
                      className="hour-timeline-marker"
                      aria-pressed={selectedSlot === slot.index}
                      aria-label={`${lane.label}: ${count} ${count === 1 ? 'record' : 'records'}, ${timelineSlotLabel(slot)}`}
                      title={`${timelineSlotLabel(slot)} · ${count} ${count === 1 ? 'record' : 'records'}`}
                      onClick={() => onToggle(slot.index)}
                    >
                      {count}
                    </button>
                  ) : (
                    <span className="hour-timeline-empty" key={slot.index} aria-hidden="true">
                      ·
                    </span>
                  )
                })}
              </div>
            </div>
          ))}
      </div>
    </div>
  )
}
