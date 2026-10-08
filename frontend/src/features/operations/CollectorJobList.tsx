import { Link } from 'react-router-dom'
import type { CollectorJob } from '../../api/operations-types'
import { operationsApi } from '../../api/operations'
import { ProbeTable } from '../health/ProbeTable'
import { StatusBadge } from '../../components/StatusBadge'
import { OperationStatus } from './OperationStatus'
import { OperationsState } from './OperationsState'
import { useOperationAction } from './useOperationAction'
import { collectorTitles, operationTime } from './format'
import { MonitoringJobResult } from './MonitoringJobResult'
import { MetricJobResult } from './MetricJobResult'

function CollectorRun({ job }: { job: CollectorJob }) {
  const action = useOperationAction()
  const cancellable =
    (job.status === 'pending' || job.status === 'running') && !job.cancel_requested
  const retryable = ['failed', 'interrupted', 'cancelled'].includes(job.status)
  return (
    <li id={`job-${job.id}`}>
      <div className="operation-step-heading">
        <h3>{collectorTitles[job.kind]}</h3>
        <OperationStatus status={job.status} />
      </div>
      <p className="operation-step-message">{job.message}</p>
      <p className="check-meta">
        Run {job.id} · Attempt {job.attempt} · Created {operationTime(job.created_at)}
      </p>
      {job.finished_at ? (
        <p className="check-meta">Finished {operationTime(job.finished_at)}</p>
      ) : null}
      {job.cancel_requested && (job.status === 'pending' || job.status === 'running') ? (
        <p role="status" className="muted">
          Cancellation requested. The worker is finishing or stopping its active check.
        </p>
      ) : null}
      <div className="operation-actions">
        {job.trace_id ? <Link to={`/traces/${job.trace_id}`}>Inspect recorded steps</Link> : null}
        {cancellable ? (
          <button
            className="button button-secondary"
            disabled={action.busy}
            onClick={() => void action.run((context) => operationsApi.cancelJob(context, job.id))}
          >
            Request cancellation
          </button>
        ) : null}
        {retryable ? (
          <button
            className="button button-secondary"
            disabled={action.busy}
            onClick={() => void action.run((context) => operationsApi.retryJob(context, job.id))}
          >
            Retry as a new run
          </button>
        ) : null}
      </div>
      <OperationsState loading={false} error={action.error} />
      {job.kind === 'portal_health' && job.result ? (
        <details className="collector-observations">
          <summary>
            Collected observations · <StatusBadge status={job.result.status} />
          </summary>
          <p className="check-meta">
            Observed {operationTime(job.result.checked_at)} · {job.result.scope}
          </p>
          <ProbeTable checks={job.result.checks} />
        </details>
      ) : null}
      {job.kind === 'enterprise_inventory' && job.result ? (
        <div className="collector-observations">
          <p>
            {job.result.resources} resources observed · {job.result.request_count} checks
            {job.result.limited ? ' · Inspection limit reached' : ''}
          </p>
          <p className="check-meta">
            Observed {operationTime(job.result.checked_at)} · Snapshot {job.result.snapshot_id}
          </p>
          <Link to="/services">Inspect your latest inventory snapshot</Link>
        </div>
      ) : null}
      {job.kind === 'monitoring_collection' && job.result ? (
        <MonitoringJobResult result={job.result} />
      ) : null}
      {job.kind === 'metric_collection' && job.result ? (
        <MetricJobResult result={job.result} />
      ) : null}
    </li>
  )
}

export function CollectorJobList({ jobs }: { jobs: CollectorJob[] }) {
  if (!jobs.length)
    return (
      <section className="empty-state">
        <h2>No collector runs yet</h2>
        <p>
          Run a configured collector above or add an enabled schedule. Its measured observations and
          progress will appear here.
        </p>
      </section>
    )
  return (
    <ol className="collector-runs" aria-label="Your collector runs">
      {jobs.map((job) => (
        <CollectorRun key={job.id} job={job} />
      ))}
    </ol>
  )
}
