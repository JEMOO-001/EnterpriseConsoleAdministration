import { Check, CircleHelp, LockKeyhole } from 'lucide-react'
import { Link } from 'react-router-dom'
import type { AccessReport } from '../../api/content-types'
const labels = {
  sharing_allows: 'Sharing prerequisite allows',
  sharing_blocks: 'Sharing restriction',
  unknown: 'Not established',
}
export function AccessTrace({ report }: { report: AccessReport }) {
  return (
    <section aria-labelledby="access-evidence">
      <div className="section-heading reference-heading">
        <h2 id="access-evidence">Evidence along dependency paths</h2>
        <span className="muted">{report.steps.length} reference checks</span>
      </div>
      <ol className="access-trace">
        {report.steps.map((step) => (
          <li key={step.node_key}>
            <div className={`trace-marker finding-${step.finding}`}>
              {step.finding === 'sharing_allows' ? (
                <Check size={18} />
              ) : step.finding === 'sharing_blocks' ? (
                <LockKeyhole size={18} />
              ) : (
                <CircleHelp size={18} />
              )}
            </div>
            <div className="trace-evidence">
              <p className="trace-path">{step.path.join(' → ')}</p>
              <h3>{step.title}</h3>
              <span className={`inspection-state finding-${step.finding}`}>
                {labels[step.finding]}
              </span>
              <p>{step.evidence}</p>
              {step.matched_groups.length ? (
                <div className="access-matched-groups">
                  <strong>Matching reported groups</strong>
                  <ul>
                    {step.matched_groups.map((group) => (
                      <li key={group.id}>
                        <Link to={`/groups/${group.id}`}>{group.title}</Link>
                      </li>
                    ))}
                  </ul>
                </div>
              ) : null}
              {step.groups_truncated ? (
                <p className="muted">Only the first 100 visible item groups were inspected.</p>
              ) : null}
              <p className="next-step">
                <strong>Next step:</strong> {step.next_step}
              </p>
            </div>
          </li>
        ))}
      </ol>
    </section>
  )
}
