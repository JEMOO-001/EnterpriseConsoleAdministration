import { useState, type FormEvent } from 'react'
import type { CollectorKind, CollectorSchedule } from '../../api/operations-types'
import { operationsApi } from '../../api/operations'
import { useOperationAction } from './useOperationAction'
import { useOperationsQuery } from './useOperationsQuery'
import { OperationsState } from './OperationsState'
import { collectorTitles, operationTime } from './format'

function ScheduleRow({ schedule }: { schedule: CollectorSchedule }) {
  const [interval, setInterval] = useState(String(schedule.interval_seconds))
  const action = useOperationAction()
  function submit(event: FormEvent) {
    event.preventDefault()
    void action.run((context) =>
      operationsApi.updateSchedule(context, schedule.id, { interval_seconds: Number(interval) }),
    )
  }
  return (
    <li>
      <div className="operation-step-heading">
        <h3>{collectorTitles[schedule.kind]}</h3>
        <span className="sharing-label">{schedule.enabled ? 'Enabled' : 'Paused'}</span>
      </div>
      <p className="check-meta">Schedule {schedule.id}</p>
      <p className="muted">
        Next run: {operationTime(schedule.next_run_at)} · Last dispatched:{' '}
        {operationTime(schedule.last_run_at)}
      </p>
      <form className="content-filters schedule-controls" onSubmit={submit}>
        <label>
          Collection interval (seconds)
          <input
            type="number"
            min={60}
            max={3600}
            step={1}
            required
            value={interval}
            onChange={(event) => setInterval(event.target.value)}
          />
        </label>
        <button
          type="submit"
          className="button button-secondary"
          disabled={action.busy || Number(interval) === schedule.interval_seconds}
        >
          Save interval
        </button>
        <button
          type="button"
          className="button button-secondary"
          disabled={action.busy}
          onClick={() =>
            void action.run((context) =>
              operationsApi.updateSchedule(context, schedule.id, { enabled: !schedule.enabled }),
            )
          }
        >
          {schedule.enabled ? 'Pause schedule' : 'Enable schedule'}
        </button>
      </form>
      <OperationsState loading={false} error={action.error} />
    </li>
  )
}

export function CollectorSchedules({
  inventoryAvailable = false,
  monitoringAvailable = false,
  metricsAvailable = false,
}: {
  inventoryAvailable?: boolean
  monitoringAvailable?: boolean
  metricsAvailable?: boolean
}) {
  const query = useOperationsQuery('schedules', [], operationsApi.schedules, {
    pollWhile: (data) => Boolean(data?.schedules.some((schedule) => schedule.enabled)),
  })
  const action = useOperationAction()
  const [interval, setInterval] = useState('300')
  const [enabled, setEnabled] = useState(false)
  const [kind, setKind] = useState<CollectorKind>('portal_health')
  function submit(event: FormEvent) {
    event.preventDefault()
    void action.run((context) =>
      operationsApi.createSchedule(context, Number(interval), enabled, kind),
    )
  }
  return (
    <section className="operations-evidence" aria-labelledby="collector-schedules-heading">
      <h2 id="collector-schedules-heading">Your schedules</h2>
      <p className="operations-limits">
        Schedules and their next run survive a Console restart and continue after sign-out.
        Inventory and monitoring use a separate backend credential; no schedule saves a browser
        token.
      </p>
      <form
        className="content-filters schedule-create"
        onSubmit={submit}
        aria-label="Add collector schedule"
      >
        <label>
          Collector
          <select value={kind} onChange={(event) => setKind(event.target.value as CollectorKind)}>
            <option value="portal_health">Public Portal health</option>
            <option value="enterprise_inventory" disabled={!inventoryAvailable}>
              Enterprise inventory
            </option>
            <option value="monitoring_collection" disabled={!monitoringAvailable}>
              Monitoring logs and statistics
            </option>
            <option value="metric_collection" disabled={!metricsAvailable}>
              Database and Windows metrics
            </option>
          </select>
        </label>
        <label>
          Collection interval (seconds)
          <input
            type="number"
            min={60}
            max={3600}
            step={1}
            required
            value={interval}
            onChange={(event) => setInterval(event.target.value)}
          />
        </label>
        <label className="schedule-enabled">
          <input
            type="checkbox"
            checked={enabled}
            onChange={(event) => setEnabled(event.target.checked)}
          />
          Enable this schedule
        </label>
        <button
          className="button button-primary"
          type="submit"
          disabled={
            action.busy ||
            (kind === 'enterprise_inventory' && !inventoryAvailable) ||
            (kind === 'monitoring_collection' && !monitoringAvailable) ||
            (kind === 'metric_collection' && !metricsAvailable)
          }
        >
          Add schedule
        </button>
      </form>
      <OperationsState
        loading={query.isPending}
        error={query.error}
        hasData={Boolean(query.data)}
      />
      <OperationsState loading={false} error={action.error} />
      {query.data ? (
        <>
          {query.data.schedules.length ? (
            <ul className="collector-schedules">
              {query.data.schedules.map((schedule) => (
                <ScheduleRow
                  key={`${schedule.id}:${schedule.interval_seconds}`}
                  schedule={schedule}
                />
              ))}
            </ul>
          ) : (
            <p className="muted">
              No schedules are configured for your account. Nothing is collected automatically until
              you enable one.
            </p>
          )}
          <p className="check-meta">{query.data.scope}</p>
        </>
      ) : null}
    </section>
  )
}
