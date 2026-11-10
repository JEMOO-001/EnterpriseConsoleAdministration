import { useId } from 'react'
import type { ResourceAverageHour } from '../../api/resource-average'

const averageReasonLabels: Record<ResourceAverageHour['reason'], string> = {
  eligible: 'Complete retained weighted hour',
  not_retained: 'No retained weighted hour',
  invalid_retained_evidence: 'Retained average evidence was not verified',
  incomplete_hour: 'The retained hour is incomplete',
  invalid_interval: 'The retained interval does not match this hour',
  invalid_capture_time: 'The retained observation time was not verified',
  unverified_unit: 'The response-time unit was not verified',
  invalid_value: 'No verified request-weighted value is available',
}

export function ResourceAverageEvidence({
  average,
  visible,
}: {
  average: ResourceAverageHour | null
  visible: boolean
}) {
  const heading = useId()
  return (
    <section className="hour-statistics" aria-labelledby={heading}>
      <h4 id={heading}>Average response time for this hour</h4>
      <p>
        {average?.eligible
          ? `${average.value_seconds!.toLocaleString('en-US', { maximumSignificantDigits: 16 })} seconds`
          : 'Unknown'}
      </p>
      <p className="monitoring-filter-help">
        {!visible
          ? 'Average response is not currently admitted for this report resource.'
          : average
            ? averageReasonLabels[average.reason]
            : 'The retained weighted average was not verified.'}
      </p>
      <p className="monitoring-filter-help">
        This uses matching request-count weights retained for the native intervals, rather than an
        arithmetic mean of interval averages. Missing weights, zero total request weight or
        incomplete coverage cannot produce a ranked full-hour average. An observed zero with valid
        positive weights remains zero.
      </p>
      {average?.observed_at ? (
        <p className="monitoring-meta">
          Retained snapshot: {average.observed_at}. This observation time does not establish
          lifecycle continuity or synchronized samples.
        </p>
      ) : null}
    </section>
  )
}
