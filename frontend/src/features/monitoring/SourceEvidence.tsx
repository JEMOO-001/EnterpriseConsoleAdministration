import type { InventoryObservation } from '../../api/inventory'
import { operationTime } from '../operations/format'

export function SourceEvidence({
  complete,
  observations,
  limitations,
}: {
  complete: boolean
  observations: InventoryObservation[]
  limitations: string[]
}) {
  return (
    <section className="monitoring-evidence">
      <h3>Source evidence</h3>
      <p>
        {complete
          ? 'The bounded source response completed.'
          : 'This source inspection is incomplete. Missing evidence remains unknown.'}{' '}
        Completion describes coverage, not system health.
      </p>
      {limitations.length ? (
        <ul className="inspection-notes">
          {limitations.map((note, i) => (
            <li key={i}>{note}</li>
          ))}
        </ul>
      ) : null}
      <ul className="monitoring-observations">
        {observations.map((observation, i) => (
          <li key={i}>
            <strong>
              {observation.availability === 'observed'
                ? 'Observed'
                : observation.availability === 'limited'
                  ? 'Limited evidence'
                  : observation.availability === 'not_configured'
                    ? 'Not configured'
                    : 'Unavailable'}
            </strong>
            <p>{observation.message}</p>
            <span>
              {operationTime(observation.checked_at)} · HTTP{' '}
              {observation.http_status ?? 'not observed'}
              {observation.arcgis_code !== null ? ` · ArcGIS ${observation.arcgis_code}` : ''}
              {observation.duration_ms !== null ? ` · ${observation.duration_ms} ms` : ''}
              {observation.failure ? ` · ${observation.failure}` : ''}
            </span>
          </li>
        ))}
      </ul>
    </section>
  )
}
