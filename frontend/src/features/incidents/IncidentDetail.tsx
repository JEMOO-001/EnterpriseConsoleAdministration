import { useId, useState } from 'react'
import type { IncidentDetail as Detail } from '../../api/incidents'
import type { IncidentsController } from './incidents-controller'
import { IncidentMembers } from './IncidentMembers'

export function IncidentDetail({
  detail,
  disabled,
  controller,
}: {
  detail: Detail
  disabled: boolean
  controller: IncidentsController
}) {
  const field = useId()
  const [note, setNote] = useState('')
  const incident = detail.incident
  return (
    <section className="operations-record" aria-labelledby={field}>
      <h3 id={field}>{incident.title}</h3>
      <p>
        Operator status: {incident.status === 'resolved' ? 'Resolved by operator' : 'Open'} ·
        Revision {incident.revision} · <bdi>{incident.id}</bdi>.
      </p>
      <p>
        This status describes the incident workflow. It does not recover the underlying alerts or
        establish environment health.
      </p>
      <IncidentMembers members={detail.members} />
      {incident.status === 'open' && (
        <form
          onSubmit={(event) => {
            event.preventDefault()
            const action =
              (event.nativeEvent as SubmitEvent).submitter?.getAttribute('value') === 'resolve'
                ? 'resolve'
                : 'note'
            void controller.preview({
              action,
              incident_id: incident.id,
              revision: incident.revision,
              note,
            })
          }}
        >
          <fieldset disabled={disabled}>
            <legend>Record an operator assertion</legend>
            <label htmlFor={field + '-note'}>Operator note or resolution reason</label>
            <textarea
              id={field + '-note'}
              required
              maxLength={1000}
              value={note}
              onChange={(event) => setNote(event.target.value)}
            />
            <p className="check-meta">
              Plain text, up to1,000 characters. Notes and membership remain immutable. No automatic
              correlation or shared-cause claim.
            </p>
            {incident.revision >= 100 && (
              <p>
                Ordinary timeline capacity is full. One event remains reserved for operator
                resolution.
              </p>
            )}
            <div className="detail-actions">
              <button
                className="button button-secondary"
                type="submit"
                name="intent"
                value="note"
                disabled={incident.revision >= 100}
              >
                Preview operator note
              </button>
              <button
                className="button button-secondary"
                type="submit"
                name="intent"
                value="resolve"
              >
                Preview operator resolution
              </button>
            </div>
          </fieldset>
        </form>
      )}
      <h4>Recorded operator timeline</h4>
      <ul className="collector-runs">
        {detail.events.map((event) => (
          <li key={event.id}>
            <strong>
              {event.action === 'resolve'
                ? 'Operator resolution'
                : event.action === 'create'
                  ? 'Operator grouping created'
                  : 'Operator note'}
            </strong>{' '}
            · Revision {event.revision}
            <p>
              <time dateTime={event.changed_at}>{new Date(event.changed_at).toLocaleString()}</time>{' '}
              · Change <bdi>{event.id}</bdi>
            </p>
            {event.note && <p style={{ whiteSpace: 'pre-wrap' }}>{event.note}</p>}
          </li>
        ))}
      </ul>
      {detail.next_start !== -1 && (
        <button
          className="button button-secondary"
          disabled={disabled}
          onClick={() => void controller.select(incident.id, detail.next_start)}
        >
          Older operator timeline
        </button>
      )}
    </section>
  )
}
