import { useId, useState } from 'react'
import type { CertPolicy } from '../../api/certificate-notice-contract'
import type { MaintenanceReason } from '../../api/alert-maintenance-contract'
import { instant } from '../../api/alert-contract-values'
import type { CertificateNoticesController } from './certificate-notices-controller'

export function CertificateMaintenance({
  policy,
  disabled,
  controller,
}: {
  policy: CertPolicy
  disabled: boolean
  controller: CertificateNoticesController
}) {
  const id = useId(),
    [start, setStart] = useState(''),
    [end, setEnd] = useState(''),
    [reason, setReason] = useState<MaintenanceReason>('planned_work')
  const window = policy.maintenance.window
  const pending =
    window !== null &&
    window.cancelled_at === null &&
    instant(window.ends_at) > instant(policy.checked_at)
  return (
    <div className="operations-evidence">
      <h3>Separate certificate maintenance</h3>
      <p>
        This private window suppresses only new certificate notice entries at evaluation time.
        Evidence and audit remain saved. It does not silence endpoint or failed-job notices or defer
        a later send.
      </p>
      <p>
        Configuration revision {policy.maintenance.revision} · Schedules{' '}
        {policy.maintenance.scheduled_windows}/100.
      </p>
      {window && (
        <p>
          Last window {window.starts_at} to {window.ends_at} ·{' '}
          {window.cancelled_at ? 'Cancelled' : 'Read current status to verify its present timing'}.
        </p>
      )}
      {pending ? (
        <button
          type="button"
          className="button button-secondary"
          disabled={disabled}
          onClick={() =>
            void controller.previewMaintenance({ action: 'cancel', window_id: window.id })
          }
        >
          Preview cancellation
        </button>
      ) : (
        <form
          onSubmit={(event) => {
            event.preventDefault()
            if (start && end && !disabled)
              void controller.previewMaintenance({
                action: 'schedule',
                starts_at: start + ':00Z',
                ends_at: end + ':00Z',
                reason,
              })
          }}
        >
          <label htmlFor={id + '-start'}>Starts at (UTC)</label>
          <input
            id={id + '-start'}
            type="datetime-local"
            value={start}
            required
            disabled={disabled}
            onChange={(event) => setStart(event.target.value)}
          />
          <label htmlFor={id + '-end'}>Ends at (UTC)</label>
          <input
            id={id + '-end'}
            type="datetime-local"
            value={end}
            required
            disabled={disabled}
            onChange={(event) => setEnd(event.target.value)}
          />
          <label htmlFor={id + '-reason'}>Reason</label>
          <select
            id={id + '-reason'}
            value={reason}
            disabled={disabled}
            onChange={(event) => setReason(event.target.value as MaintenanceReason)}
          >
            <option value="planned_work">Planned work</option>
            <option value="upgrade">Upgrade</option>
            <option value="investigation">Investigation</option>
          </select>
          <button
            type="submit"
            className="button button-secondary"
            disabled={disabled || policy.maintenance.scheduled_windows >= 100 || !start || !end}
          >
            Preview schedule
          </button>
        </form>
      )}
      <p className="check-meta">
        Choose a future UTC start within seven days and a one-minute to one-day window. Up to 100
        lifetime schedules per policy; existing cancellation remains available at capacity. Shared
        limits: 10,000 schedules, 1,000 saved policy configurations and 20,000 audit entries across
        the Console.
      </p>
    </div>
  )
}
