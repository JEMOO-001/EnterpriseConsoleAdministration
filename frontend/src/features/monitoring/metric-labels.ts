import type { UsageMetric } from '../../api/monitoring'

export const metricLabels: Record<UsageMetric, string> = {
  RequestCount: 'Request count',
  RequestsFailed: 'Failed requests',
  RequestsTimedOut: 'Timed-out requests',
  RequestMaxResponseTime: 'Maximum response time',
  RequestAvgResponseTime: 'Average response time',
  ServiceRunningInstancesMax: 'Maximum running instances',
}
