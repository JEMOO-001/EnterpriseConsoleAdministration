import type { DatabaseMetric } from '../../api/database.ts'

export function databaseValue(metric: Pick<DatabaseMetric, 'exact_value' | 'missing'>): string {
  if (metric.exact_value === null)
    return metric.missing === 'invalid_value' ? 'Invalid source value' : 'Not reported'
  // The numeric JSON field cannot preserve every database counter; use the lossless text.
  return BigInt(metric.exact_value).toLocaleString('en-US')
}
