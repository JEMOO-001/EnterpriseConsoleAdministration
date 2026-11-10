import { useId, useState } from 'react'
import type { IncidentOpenings } from '../../api/incidents'
import type { IncidentsController } from './incidents-controller'

export function IncidentCreate({
  openings,
  disabled,
  controller,
}: {
  openings: IncidentOpenings | null
  disabled: boolean
  controller: IncidentsController
}) {
  const field = useId()
  const [title, setTitle] = useState('')
  const [selected, setSelected] = useState<string[]>([])
  return (
    <section aria-labelledby={field}>
      <h3 id={field}>Group saved alert openings</h3>
      <p>
        Each page examines up to20 saved evaluations, including archived ones. Only verified opening
        records are shown. An empty page does not establish that no other openings exist.
      </p>
      {openings?.limited && (
        <p role="status">
          Some saved evidence on this page could not be verified. It remains unknown.
        </p>
      )}
      <form
        onSubmit={(event) => {
          event.preventDefault()
          void controller.preview({ action: 'create', revision: 0, title, member_ids: selected })
        }}
      >
        <fieldset disabled={disabled || !openings}>
          <legend>Choose up to ten openings</legend>
          <label htmlFor={field + '-title'}>Operator incident title</label>
          <input
            id={field + '-title'}
            value={title}
            required
            maxLength={120}
            onChange={(event) => setTitle(event.target.value)}
          />
          {!openings && (
            <p>
              No current verified evaluation page is available. Load records before creating an
              incident.
            </p>
          )}
          {openings?.members.length === 0 && <p>No verified openings on this page.</p>}
          <ul className="reference-list">
            {openings?.members.map((member) => (
              <li key={member.id}>
                <label>
                  <input
                    type="checkbox"
                    checked={selected.includes(member.id)}
                    disabled={!selected.includes(member.id) && selected.length >= 10}
                    onChange={(event) =>
                      setSelected((current) =>
                        event.target.checked
                          ? [...current, member.id]
                          : current.filter((id) => id !== member.id),
                      )
                    }
                  />{' '}
                  {member.probe} · <bdi>{member.id}</bdi> ·{' '}
                  {member.current_state.replaceAll('_', ' ')}
                </label>
              </li>
            ))}
          </ul>
          <p>
            {selected.length}/10 selected. Selections from earlier evaluation pages stay selected in
            this workspace and are rechecked in the server preview. They are cleared when this
            account workspace closes.
          </p>
          {selected.map((id) => (
            <button
              key={id}
              className="button button-secondary"
              type="button"
              onClick={() => setSelected((current) => current.filter((value) => value !== id))}
            >
              Remove <bdi>{id}</bdi>
            </button>
          ))}
          <button className="button button-primary" type="submit" disabled={!selected.length}>
            Preview incident grouping
          </button>
        </fieldset>
      </form>
    </section>
  )
}
