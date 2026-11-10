import { useEffect, useState, useSyncExternalStore } from 'react'
import { IncidentsController } from './incidents-controller'
import { IncidentCreate } from './IncidentCreate'
import { IncidentDetail } from './IncidentDetail'
import { IncidentRequests } from './IncidentRequests'
import { IncidentPreview } from './IncidentPreview'

export default function IncidentsWorkspace({ context }: { context: string }) {
  const [controller] = useState(() => new IncidentsController(context))
  const state = useSyncExternalStore(controller.subscribe, controller.snapshot)
  useEffect(() => {
    void controller.activate()
    return () => controller.dispose()
  }, [controller])
  const disabled = state.busy || state.uncertain || !!state.preview
  return (
    <section aria-labelledby="private-incidents-heading">
      <h2 id="private-incidents-heading">Private operator incidents</h2>
      <p>
        Group your saved alert openings, keep operator notes and explicitly resolve the incident
        workflow. These actions do not change health alerts, native systems or notification
        delivery. Membership is fixed after creation; reopening and automatic correlation are not
        implemented.
      </p>
      <button
        className="button button-secondary"
        disabled={state.busy}
        onClick={() => void controller.load()}
      >
        Load current incident records
      </button>
      {state.busy && <p role="status">Reading or saving private incident records…</p>}
      {state.error && (
        <p className="error-notice" role="alert">
          {state.error}
        </p>
      )}
      {state.list && (
        <section className="operations-record" aria-labelledby="incident-list-heading">
          <h3 id="incident-list-heading">Your incidents</h3>
          {!state.list.incidents.length && <p>No incidents on this page.</p>}
          <ul className="collector-runs">
            {state.list.incidents.map((incident) => (
              <li key={incident.id}>
                <button
                  className="button button-secondary"
                  disabled={state.busy}
                  onClick={() => void controller.select(incident.id)}
                >
                  {incident.title}
                </button>
                <p>
                  {incident.status === 'resolved' ? 'Operator resolved' : 'Open'} ·{' '}
                  {incident.member_count} members · Revision {incident.revision}
                </p>
              </li>
            ))}
          </ul>
          <div className="detail-actions">
            <button
              className="button button-secondary"
              disabled={state.busy}
              onClick={() => void controller.listPage(0)}
            >
              Newest incidents
            </button>
            {state.list.next_start !== -1 && (
              <button
                className="button button-secondary"
                disabled={state.busy}
                onClick={() => void controller.listPage(state.list!.next_start)}
              >
                Older incidents
              </button>
            )}
          </div>
        </section>
      )}
      <IncidentCreate openings={state.openings} disabled={disabled} controller={controller} />
      {state.openings && (
        <>
          <div className="detail-actions">
            <button
              className="button button-secondary"
              disabled={state.busy}
              onClick={() => void controller.openingPage(0)}
            >
              Newest saved evaluation page
            </button>
            {state.openings.next_start !== -1 && (
              <button
                className="button button-secondary"
                disabled={state.busy}
                onClick={() => void controller.openingPage(state.openings!.next_start)}
              >
                Next saved evaluation page
              </button>
            )}
          </div>
        </>
      )}
      {state.detail && (
        <IncidentDetail
          key={state.detail.incident.id + ':' + state.detail.incident.revision}
          detail={state.detail}
          disabled={disabled}
          controller={controller}
        />
      )}
      {state.preview && (
        <IncidentPreview
          key={state.preview.id}
          preview={state.preview}
          busy={state.busy}
          uncertain={state.uncertain}
          controller={controller}
        />
      )}
      <IncidentRequests context={context} onRestore={controller.restoreRequest} />
      <p className="check-meta">
        Up to100 incidents per account,1,000 globally; up to100 ordinary timeline entries per
        incident plus one reserved operator-resolution entry. The manual request picker can restore
        recorded references; recording is bounded and does not automatically block all new sessions.
      </p>
    </section>
  )
}
