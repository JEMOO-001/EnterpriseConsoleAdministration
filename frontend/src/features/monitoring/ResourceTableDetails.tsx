import { useState } from 'react'
import type { ResourceHourRow } from '../../api/resource-table'
import { HourInvestigationPanel } from './HourInvestigationPanel'
import { HourServiceStatistics } from './HourServiceStatistics'
import { ResourceAverageEvidence } from './ResourceAverageEvidence'

export function ResourceTableDetails({
  row,
  hourField,
  busy,
}: {
  row: ResourceHourRow
  hourField: string
  busy: boolean
}) {
  const [investigate, setInvestigate] = useState(false)
  return (
    <section className="monitoring-evidence" aria-label={`Evidence for ${row.resource_ref}`}>
      <h4>{row.resource_ref}</h4>
      <ResourceAverageEvidence average={row.average} visible={row.average_visible} />
      <HourServiceStatistics statistics={row.statistics} />
      {row.average_visible ? (
        investigate ? (
          <HourInvestigationPanel
            source={row.statistics.source}
            reportRef={row.statistics.report_ref}
            resourceRef={row.resource_ref}
            hourField={hourField}
            busy={busy}
          />
        ) : (
          <button
            type="button"
            className="button button-secondary"
            disabled={busy}
            onClick={() => setInvestigate(true)}
          >
            Investigate this resource and hour
          </button>
        )
      ) : (
        <p className="monitoring-filter-help">
          The existing hour investigation requires a currently visible average-response series in
          seconds. It was not verified for this resource.
        </p>
      )}
    </section>
  )
}
