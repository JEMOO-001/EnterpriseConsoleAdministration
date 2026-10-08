import type { InventoryObservation as Observation } from '../../api/inventory'
import { StatusBadge } from '../../components/StatusBadge'
import { operationTime } from '../operations/format'

export function InventoryObservation({ observation }: { observation: Observation }) {
  return (
    <div className="inventory-observation">
      <StatusBadge status={observation.health} />
      <p>{observation.message}</p>
      <p className="check-meta">
        {observation.availability.replaceAll('_', ' ')} · {operationTime(observation.checked_at)}
        {observation.duration_ms !== null ? ` · ${observation.duration_ms} ms` : ''}
        {observation.http_status !== null ? ` · HTTP ${observation.http_status}` : ''}
        {observation.arcgis_code !== null ? ` · ArcGIS ${observation.arcgis_code}` : ''}
        {observation.failure ? ` · ${observation.failure}` : ''}
      </p>
      <code>{observation.source}</code>
    </div>
  )
}
