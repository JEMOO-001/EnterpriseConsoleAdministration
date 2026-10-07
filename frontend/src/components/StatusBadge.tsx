import type { HealthStatus } from '../api/types'
const labels: Record<HealthStatus, string> = {
  healthy: 'Healthy',
  degraded: 'Degraded',
  down: 'Unavailable',
  unknown: 'Unknown',
}
export function StatusBadge({ status }: { status: HealthStatus }) {
  return (
    <span className={`status-badge status-${status}`}>
      <span className="status-dot" aria-hidden="true" />
      {labels[status]}
    </span>
  )
}
