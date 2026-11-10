import { useId, useState } from 'react'
import type { MaintenanceState, MaintenanceChoice } from '../../api/alerts'
import type { MaintenanceReason } from '../../api/alert-maintenance-contract'

export function MaintenanceControls<P extends string>({
  probe,
  state,
  disabled,
  controller,
  description,
}: {
  probe: P
  state: MaintenanceState
  disabled: boolean
  controller: { previewMaintenance: (probe: P, choice: MaintenanceChoice) => unknown }
  description?: string
}) {
  const formId = useId()
  const [starts, setStarts] = useState('')
  const [ends, setEnds] = useState('')
  const [reason, setReason] = useState<MaintenanceReason>('planned_work')
  const window = state.window
  return (
    <section aria-labelledby={formId}>
      <h4 id={formId}>Private notification maintenance</h4>
      <p>
        Configuration revision {state.revision} · {state.scheduled_windows}/100 schedules used.
      </p>
      {window ? (
        <p>
          Window <bdi>{window.id}</bdi>: <time dateTime={window.starts_at}>{window.starts_at}</time>{' '}
          to <time dateTime={window.ends_at}>{window.ends_at}</time> ·{' '}
          {window.reason.replaceAll('_', ' ')}.
          {window.cancelled_at && <> Canceled at {window.cancelled_at}.</>}
        </p>
      ) : (
        <p>No maintenance window is recorded.</p>
      )}
      <p>
        {description ??
          'Only explicit evaluation during this UTC interval suppresses a new in-app notification. Alert state and evidence remain recorded. There is no deferred notification or external send.'}
      </p>
      <form
        onSubmit={(event) => {
          event.preventDefault()
          void controller.previewMaintenance(probe, {
            action: 'schedule',
            starts_at: starts + (starts.length === 16 ? ':00Z' : 'Z'),
            ends_at: ends + (ends.length === 16 ? ':00Z' : 'Z'),
            reason,
          })
        }}
      >
        <fieldset disabled={disabled}>
          <legend>Preview a new window</legend>
          <label htmlFor={formId + '-start'}>Starts (UTC)</label>
          <input
            id={formId + '-start'}
            type="datetime-local"
            required
            step={60}
            value={starts}
            onChange={(event) => setStarts(event.target.value)}
          />
          <label htmlFor={formId + '-end'}>Ends (UTC)</label>
          <input
            id={formId + '-end'}
            type="datetime-local"
            required
            step={60}
            value={ends}
            onChange={(event) => setEnds(event.target.value)}
          />
          <label htmlFor={formId + '-reason'}>Reason</label>
          <select
            id={formId + '-reason'}
            value={reason}
            onChange={(event) => setReason(event.target.value as MaintenanceReason)}
          >
            <option value="planned_work">Planned work</option>
            <option value="upgrade">Upgrade</option>
            <option value="investigation">Investigation</option>
          </select>
          <p className="check-meta">
            Start within seven days; duration one minute to one day. An unended, uncanceled window
            must be canceled before another can be scheduled. Times entered here are UTC.
          </p>
          <button
            className="button button-secondary"
            type="submit"
            disabled={state.scheduled_windows >= 100}
          >
            Preview maintenance window
          </button>
        </fieldset>
      </form>
      {window && !window.cancelled_at && (
        <button
          className="button button-secondary"
          disabled={disabled}
          onClick={() =>
            void controller.previewMaintenance(probe, { action: 'cancel', window_id: window.id })
          }
        >
          Preview cancellation of this window
        </button>
      )}
    </section>
  )
}
