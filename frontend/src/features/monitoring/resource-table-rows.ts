import {
  hourStatisticDefinitions,
  type HourStatistic,
  type HourStatisticMetric,
} from '../../api/hour-statistics.ts'
import type { ResourceHourRow } from '../../api/resource-table.ts'

export const resourceMetricDefinitions = [
  ...hourStatisticDefinitions.slice(0, 3),
  {
    metric: 'RequestAvgResponseTime',
    label: 'Average response time',
    unit: 'seconds',
    aggregation: 'request_weighted_mean',
  },
  ...hourStatisticDefinitions.slice(3),
] as const
export type ResourceTableMetric = HourStatisticMetric | 'RequestAvgResponseTime'
export type ResourceTableStatistic = Pick<HourStatistic, 'value' | 'state'>

export function resourceMetricEvidence(
  row: ResourceHourRow,
  metric: ResourceTableMetric,
): ResourceTableStatistic {
  if (metric === 'RequestAvgResponseTime') {
    const average = row.average
    return {
      value: average?.eligible ? average.value_seconds : null,
      state: !row.average_visible
        ? 'not_currently_visible'
        : average?.eligible
          ? 'complete'
          : !average || average.reason === 'not_retained'
            ? 'not_retained'
            : average.reason === 'incomplete_hour'
              ? 'partial'
              : 'invalid_evidence',
    }
  }
  const statistic = row.statistics.items.find((item) => item.metric === metric)
  if (!statistic) throw new Error('The selected hourly metric was not verified.')
  return statistic
}

export interface RankedResource {
  row: ResourceHourRow
  statistic: ResourceTableStatistic
  rank: number | null
}

export function rankResourceRows(
  rows: readonly ResourceHourRow[],
  metric: ResourceTableMetric,
): RankedResource[] {
  if (!resourceMetricDefinitions.some((definition) => definition.metric === metric))
    throw new Error('Choose a supported hourly metric.')
  const selected = rows.map((row) => {
    const statistic = resourceMetricEvidence(row, metric)
    return { row, statistic, rank: null as number | null }
  })
  const complete = (item: RankedResource) =>
    item.statistic.state === 'complete' && item.statistic.value !== null
  selected.sort((left, right) => {
    if (complete(left) !== complete(right)) return complete(left) ? -1 : 1
    if (complete(left) && complete(right) && left.statistic.value !== right.statistic.value)
      return right.statistic.value! - left.statistic.value!
    return left.row.resource_ref < right.row.resource_ref
      ? -1
      : left.row.resource_ref > right.row.resource_ref
        ? 1
        : 0
  })
  let rank = 0
  return selected.map((item) => ({ ...item, rank: complete(item) ? ++rank : null }))
}
