import { ArrowRight, CheckCircle2, CircleHelp, TriangleAlert } from 'lucide-react'
import { Link } from 'react-router-dom'
import type { HealthOverview } from '../../api/types'
import { StatusBadge } from '../../components/StatusBadge'

export function HealthSummary({ overview }: { overview: HealthOverview }) {
  const healthy = overview.checks.filter((check) => check.status === 'healthy').length
  const needsAttention = overview.checks.filter(
    (check) => check.status === 'degraded' || check.status === 'down',
  ).length
  const unknown = overview.checks.filter((check) => check.status === 'unknown').length
  return (
    <section className="health-summary" aria-labelledby="summary-title">
      <div className="summary-title">
        <div>
          <h2 id="summary-title">Observed endpoint status</h2>
          <p>{overview.scope}</p>
        </div>
        <StatusBadge status={overview.status} />
      </div>
      <dl className="summary-counts">
        <div>
          <dt>
            <CheckCircle2 size={17} />
            Responding normally
          </dt>
          <dd>
            {healthy}
            <span> / {overview.checks.length} checks</span>
          </dd>
        </div>
        <div>
          <dt>
            <TriangleAlert size={17} />
            Needs attention
          </dt>
          <dd>
            {needsAttention}
            <span> checks</span>
          </dd>
        </div>
        <div>
          <dt>
            <CircleHelp size={17} />
            Not established
          </dt>
          <dd>
            {unknown}
            <span> checks</span>
          </dd>
        </div>
      </dl>
      <div className="summary-footnote">
        <span>
          These checks cover Portal reachability. Full Enterprise health is not connected yet.
        </span>
        <Link to="/settings">
          Connection details
          <ArrowRight size={15} />
        </Link>
      </div>
    </section>
  )
}
