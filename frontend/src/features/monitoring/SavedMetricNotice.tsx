import type { SavedMetric } from '../../api/metric-collections'
import { operationTime } from '../operations/format'

export function SavedMetricNotice({ collection }: { collection: SavedMetric }) {
  return (
    <section className="monitoring-evidence">
      <h3>Private saved metric snapshot</h3>
      <p className="monitoring-meta">
        Collected {operationTime(collection.collected_at)} · Collection {collection.id}
      </p>
      <p>This is historical evidence. Read current metrics to observe the source again.</p>
      <ul className="inspection-notes">
        {collection.limitations.map((note, index) => (
          <li key={`${index}-${note}`}>{note}</li>
        ))}
      </ul>
    </section>
  )
}
