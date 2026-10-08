import { Link } from 'react-router-dom'
import type { MonitoringCollectionResult } from '../../api/operations-types'
import { operationTime } from './format'

export function MonitoringJobResult({ result }: { result: MonitoringCollectionResult }) {
  return (
    <div className="collector-observations">
      <p>
        {result.collections.length} of {result.planned} selections saved ·{' '}
        {result.complete ? 'Retained source coverage complete' : 'Incomplete collection coverage'}
      </p>
      <p className="check-meta">Observed {operationTime(result.checked_at)}</p>
      {result.collections.length ? (
        <ul aria-label="Saved monitoring collections">
          {result.collections.map((collection) => (
            <li key={collection.collection_id}>
              {collection.source} ·{' '}
              {collection.kind === 'logs' ? 'Warning and error logs' : 'Statistics'}
              {' · '}
              {collection.complete ? 'Complete retained coverage' : 'Limited retained coverage'}
              <p className="check-meta">Collection {collection.collection_id}</p>
            </li>
          ))}
        </ul>
      ) : null}
      <p className="muted">
        Repeated snapshots can overlap. Do not sum their counts. Monitoring shows your latest saved
        view for each source; later runs can replace that view.
      </p>
      <Link to="/monitoring">Inspect your latest saved monitoring views</Link>
    </div>
  )
}
