import type { JobStatus, StepStatus } from '../../api/operations-types'

const labels: Record<JobStatus | StepStatus, string> = {
  pending: 'Queued',
  running: 'Running',
  succeeded: 'Completed',
  ok: 'Completed',
  failed: 'Failed',
  cancelled: 'Cancelled',
  interrupted: 'Interrupted',
  skipped: 'Skipped',
}
export function OperationStatus({ status }: { status: JobStatus | StepStatus }) {
  const tone =
    status === 'ok' || status === 'succeeded'
      ? 'healthy'
      : status === 'failed'
        ? 'down'
        : status === 'running' || status === 'interrupted'
          ? 'degraded'
          : 'unknown'
  return <span className={`status-badge status-${tone}`}>{labels[status]}</span>
}
