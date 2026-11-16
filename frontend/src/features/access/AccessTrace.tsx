import { Check, CircleHelp, LockKeyhole } from 'lucide-react'
import { Link } from 'react-router-dom'
import type { AccessReport } from '../../api/content-types'
import { validItemId } from '../../api/content'
import { userDetailUrl } from '../../api/directory'
import { accessStepPresentation } from './presentation'
export function AccessTrace({ report }: { report: AccessReport }) {
  return (
    <section aria-labelledby="access-evidence">
      <div className="section-heading reference-heading">
        <h2 id="access-evidence">Items to review</h2>
        <span className="muted">{report.steps.length} items and references</span>
      </div>
      <ol className="access-trace">
        {report.steps.map((step) => {
          const presentation = accessStepPresentation(step)
          return (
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
                <h3>
                  <bdi>{step.title}</bdi>
                </h3>
                {step.item_type ? <p className="trace-path">{step.item_type}</p> : null}
                <span className={`inspection-state finding-${step.finding}`}>
                  {presentation.label}
                </span>
                <p>{presentation.description}</p>
                <div className="trace-actions">
                  {validItemId(step.node_key) ? (
                    <Link to={`/content/${step.node_key}`}>Review item</Link>
                  ) : null}
                  {report.username ? (
                    <Link to={userDetailUrl(report.username)}>User & groups</Link>
                  ) : null}
                </div>
                <details className="trace-details">
                  <summary>Why this result?</summary>
                  <p className="trace-path">
                    {step.path.map((title, index) => (
                      <span key={`${index}-${title}`}>
                        {index ? <span aria-hidden="true"> → </span> : null}
                        <bdi>{title}</bdi>
                      </span>
                    ))}
                  </p>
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
                </details>
              </div>
            </li>
          )
        })}
      </ol>
    </section>
  )
}
