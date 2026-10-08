import { Link } from 'react-router-dom'
import type { MetricCollectionResult } from '../../api/operations-types'
import { operationTime } from './format'

export function MetricJobResult({ result }: { result: MetricCollectionResult }) {
  return (
    <div className="collector-observations">
      <p>
        {result.collections.length} of {result.planned} metric selections saved ·{' '}
        {result.complete ? 'Retained coverage complete' : 'Incomplete retained coverage'}
      </p>
      <p className="check-meta">Observed {operationTime(result.checked_at)}</p>
      <ul aria-label="Saved metric collections">
        {result.collections.map((item) => (
          <li key={item.collection_id}>
            {item.source} · {item.kind === 'database' ? 'Database' : 'Windows & IIS'} ·{' '}
            {item.complete ? 'Complete retained coverage' : 'Limited retained coverage'}
            <p className="check-meta">Collection {item.collection_id}</p>
            <Link
              to={`${item.kind === 'database' ? '/monitoring/databases' : '/monitoring/hosts'}?${new URLSearchParams({ source: item.source })}`}
            >
              Open metric source for {item.source}
            </Link>
          </li>
        ))}
      </ul>
      <p className="muted">{result.interpretation}</p>
    </div>
  )
}
