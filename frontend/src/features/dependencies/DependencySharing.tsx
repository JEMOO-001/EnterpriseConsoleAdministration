import { Link } from 'react-router-dom'
import type { DependencyReport } from '../../api/content-types'
import { sharingReasons } from '../../api/dependency-sharing'
import { SharingBadge } from '../content/SharingBadge'

export function DependencySharing({ report }: { report: DependencyReport }) {
  const nodes = new Map(report.nodes.map((node) => [node.key, node]))
  const checks = report.sharing_checks
  const reviews = checks?.filter((check) => check.state === 'review').length ?? 0
  const states = {
    compatible: 'No broad mismatch observed',
    review: 'Review sharing',
    unknown: 'Not verified',
  }
  return (
    <section className="settings-section">
      <h2>Sharing compatibility</h2>
      <p className="muted">
        Broad sharing labels on these links only. Group sharing, privileges and service access can
        change the outcome. This does not test a user’s access or recommend making content public.
      </p>
      {!checks ? (
        <p>Sharing checks were not included in this result.</p>
      ) : !checks.length ? (
        <p>
          No dependency links were recorded. This does not establish that the item has no
          dependencies.
        </p>
      ) : (
        <details open={reviews > 0 ? true : undefined}>
          <summary>
            {reviews
              ? `${reviews} link(s) need sharing review`
              : 'Review sharing evidence for each link'}
          </summary>
          <ul className="dependency-list">
            {checks.map((check) => (
              <li className="dependency-node" key={`${check.source}:${check.target}`}>
                <strong>
                  <bdi>
                    {nodes.get(check.source)?.item?.title ?? nodes.get(check.source)?.target}
                  </bdi>
                  {' → '}
                  <bdi>
                    {nodes.get(check.target)?.item?.title ?? nodes.get(check.target)?.target}
                  </bdi>
                </strong>
                <p>
                  Referencing item:{' '}
                  <SharingBadge sharing={nodes.get(check.source)?.item?.sharing ?? 'unknown'} />
                  {' · '}Dependency:{' '}
                  <SharingBadge sharing={nodes.get(check.target)?.item?.sharing ?? 'unknown'} />
                </p>
                <p>
                  <strong>{states[check.state]}</strong> · {sharingReasons[check.reason].text}
                </p>
                {check.state !== 'compatible' && /^[a-f0-9]{32}$/.test(check.target) ? (
                  <Link className="text-button" to={`/access?item=${check.target}`}>
                    Choose a user to investigate this item’s access
                  </Link>
                ) : null}
              </li>
            ))}
          </ul>
        </details>
      )}
    </section>
  )
}
