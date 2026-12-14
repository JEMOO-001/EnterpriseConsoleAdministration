import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { readActivity, type ActivityArea } from '../../api/activity'
import { describeAction, describeOutcome } from './activity-model'
import { Card, Tag } from './kit'

const AREAS: Array<[ActivityArea | null, string]> = [
  [null, 'Everything'],
  ['people', 'People'],
  ['groups', 'Groups'],
  ['roles', 'Roles'],
  ['settings', 'Settings'],
]

/** Settings > Activity: who changed what through this Console, newest first. */
export function ActivityPanel() {
  const [area, setArea] = useState<ActivityArea | null>(null)
  const activity = useQuery({
    queryKey: ['jean-activity', area],
    queryFn: ({ signal }) => readActivity(area, signal),
    retry: false,
  })
  const events = activity.data?.events ?? []
  return (
    <Card>
      <h2 style={{ marginTop: 0 }}>Activity</h2>
      <p className="j-muted">
        Changes made through this Console, by anyone who signs in to it. Passwords and imported
        files are never recorded.
      </p>
      <p>
        {AREAS.map(([id, label]) => (
          <button
            key={label}
            type="button"
            className={area === id ? 'j-btn' : 'j-btn2'}
            aria-pressed={area === id}
            onClick={() => setArea(id)}
            style={{ marginRight: 8 }}
          >
            {label}
          </button>
        ))}
      </p>
      {activity.isPending ? <p className="j-muted">Reading the record…</p> : null}
      {activity.isError ? (
        <p role="alert" className="j-problem">
          {activity.error.message}
        </p>
      ) : null}
      {activity.data && events.length === 0 ? (
        <p className="j-muted">Nothing has been changed through this Console yet.</p>
      ) : null}
      {events.map((event) => {
        const outcome = describeOutcome(event.outcome)
        return (
          <div className="j-row" key={event.id}>
            <div className="grow">
              <strong>{describeAction(event.action)}</strong>
              {event.target ? <> · {event.target}</> : null}
              <div className="j-muted">
                {event.actor} · {new Date(event.occurred_at).toLocaleString()}
              </div>
              {event.detail ? <div className="j-muted">{event.detail}</div> : null}
            </div>
            <Tag tone={outcome.tone}>{outcome.label}</Tag>
          </div>
        )
      })}
      {activity.data?.limited ? (
        <p className="j-muted">Only the newest 100 entries are shown.</p>
      ) : null}
    </Card>
  )
}
