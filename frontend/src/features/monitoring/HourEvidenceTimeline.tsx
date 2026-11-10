import { useId, useState } from 'react'
import type { HourEvidenceRows } from './hour-evidence-rows'
import { HourEvidencePointRow } from './HourEvidencePointRow'
import { HourTimelineChart } from './HourTimelineChart'
import {
  buildHourTimeline,
  emptyHourTimelineMessage,
  hourTimelineLanes,
  selectHourTimelinePoints,
  timelineSlotLabel,
  type HourTimelineLane,
} from './hour-timeline'

const pageSize = 25

export function HourEvidenceTimeline({ rows }: { rows: HourEvidenceRows }) {
  const helpId = useId()
  const headingId = useId()
  const [lanes, setLanes] = useState<HourTimelineLane[]>(hourTimelineLanes.map((lane) => lane.key))
  const [slot, setSlot] = useState<number | null>(null)
  const [page, setPage] = useState(0)
  const timeline = buildHourTimeline(rows)
  const points = selectHourTimelinePoints(rows, lanes, slot)
  const offset = Math.min(page, Math.max(0, Math.ceil(points.length / pageSize) - 1)) * pageSize
  const visiblePoints = points.slice(offset, offset + pageSize)
  const windowLabel =
    slot === null ? 'Whole selected hour' : timelineSlotLabel(timeline.slots[slot])

  return (
    <section className="hour-timeline" aria-labelledby={headingId}>
      <h4 id={headingId}>Hour timeline</h4>
      <p id={helpId} className="monitoring-filter-help">
        Each marker counts returned records in a five-minute window, including its start and
        excluding its end. Select a marker to inspect that window across the enabled evidence types.
        Activating a selected marker again clears the window. Unmarked windows have no returned
        records; coverage remains unknown. Clocks and sources are independent; time overlap does not
        prove a cause. Metric markers use capture time, with native sample times in the records
        below.
      </p>
      <fieldset className="hour-timeline-filters">
        <legend>Show evidence</legend>
        {hourTimelineLanes.map((lane) => (
          <label key={lane.key}>
            <input
              type="checkbox"
              checked={lanes.includes(lane.key)}
              onChange={() => {
                setLanes((current) =>
                  current.includes(lane.key)
                    ? current.filter((key) => key !== lane.key)
                    : [...current, lane.key],
                )
                setPage(0)
              }}
            />
            {lane.label} ({timeline.counts[lane.key]})
          </label>
        ))}
      </fieldset>
      <HourTimelineChart
        rows={rows}
        timeline={timeline}
        lanes={lanes}
        selectedSlot={slot}
        onToggle={(index) => {
          setSlot((current) => (current === index ? null : index))
          setPage(0)
        }}
        helpId={helpId}
      />
      <div className="hour-timeline-selection">
        <p role="status">
          {windowLabel} · {points.length} of {rows.points.length} returned records match
        </p>
        {slot !== null ? (
          <button
            type="button"
            className="button button-secondary"
            onClick={() => {
              setSlot(null)
              setPage(0)
            }}
          >
            Show whole hour
          </button>
        ) : null}
      </div>
      {points.length ? (
        <>
          <div
            className="table-scroll"
            role="region"
            tabIndex={0}
            aria-label="Matching reported-time evidence records"
          >
            <table className="probe-table usage-points-table hour-evidence-table">
              <caption>
                {windowLabel}: records {offset + 1}–{offset + visiblePoints.length} of{' '}
                {points.length}, oldest reported timestamp first; clocks remain independent.
                Original reported UTC precision is preserved.
              </caption>
              <thead>
                <tr>
                  <th scope="col">Reported time (UTC)</th>
                  <th scope="col">Time axis</th>
                  <th scope="col">Reported source alias</th>
                  <th scope="col">Evidence</th>
                  <th scope="col">Separate native sample time</th>
                </tr>
              </thead>
              <tbody>
                {visiblePoints.map((point) => (
                  <HourEvidencePointRow key={point.id} point={point} />
                ))}
              </tbody>
            </table>
          </div>
          {points.length > pageSize ? (
            <nav className="pagination" aria-label="Evidence record pages">
              <p>
                Records {offset + 1}–{offset + visiblePoints.length} of {points.length}
              </p>
              <div>
                <button
                  type="button"
                  className="button button-secondary"
                  disabled={offset === 0}
                  onClick={() => setPage(Math.max(0, offset / pageSize - 1))}
                >
                  Previous records
                </button>
                <button
                  type="button"
                  className="button button-secondary"
                  disabled={offset + pageSize >= points.length}
                  onClick={() => setPage(offset / pageSize + 1)}
                >
                  Next records
                </button>
              </div>
            </nav>
          ) : null}
        </>
      ) : (
        <p>{emptyHourTimelineMessage(rows, lanes, slot)}</p>
      )}
    </section>
  )
}
