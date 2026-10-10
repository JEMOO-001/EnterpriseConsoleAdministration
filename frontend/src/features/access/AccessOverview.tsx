import type { AccessReport } from '../../api/content-types'
import { accessOverview } from './presentation'

export function AccessOverview({ report }: { report: AccessReport }) {
  const { title, counts } = accessOverview(report)
  const item = report.steps.find((step) => step.node_key === report.item_id)
  return (
    <section className="access-verdict" aria-labelledby="access-verdict">
      <p className="access-selection">
        <strong>
          <bdi>{report.username || 'Public audience'}</bdi>
        </strong>{' '}
        · <bdi>{item?.title || 'Selected item'}</bdi>
      </p>
      <h2 id="access-verdict">{title}</h2>
      <p>
        {counts.passed} sharing checks passed · {counts.restricted} restricted · {counts.review}{' '}
        need review
      </p>
      <p>Viewing and editing with the user’s own session have not been tested.</p>
      {report.subject?.disabled ? (
        <p role="status">Review the account state before testing access.</p>
      ) : null}
      <a href="#access-evidence">Review the items below</a>
    </section>
  )
}
