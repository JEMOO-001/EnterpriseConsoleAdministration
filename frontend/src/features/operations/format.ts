export function operationTime(value: string | null) {
  return value ? new Date(value).toLocaleString() : 'Not yet recorded'
}
export function operationDuration(value: number | null) {
  return value === null
    ? 'Not yet recorded'
    : `${value.toLocaleString(undefined, { maximumFractionDigits: 1 })} ms`
}
export const operationTitles: Record<string, string> = {
  'content.search': 'Content search',
  'content.detail': 'Item details',
  'content.sharing': 'Visible item group sharing',
  'dependencies.inspect': 'Dependency inspection',
  'access.investigate': 'Access investigation',
  'directory.users': 'User search',
  'directory.user_detail': 'User profile',
  'directory.groups': 'Group search',
  'directory.group': 'Group details',
  'directory.group_members': 'Group members',
  'directory.roles': 'Custom roles',
  'performance.portal_information': 'Portal Sharing information probe',
  'performance.portal_search': 'Authenticated Portal search probe',
  'performance.server_information': 'Configured Server information probe',
  'performance.service_empty_count': 'Configured service empty-count probe',
  'jobs.portal_health': 'Portal health collection',
  'jobs.enterprise_inventory': 'Enterprise inventory collection',
  'jobs.monitoring_collection': 'Monitoring collection',
  'jobs.metric_collection': 'Database and host metric collection',
}

export function operationName(value: string) {
  return operationTitles[value] ?? value.replace(/[_.]/g, ' ')
}
import type { CollectorKind } from '../../api/operations-types'

export const collectorTitles: Record<CollectorKind, string> = {
  portal_health: 'Portal endpoint health',
  enterprise_inventory: 'Enterprise inventory',
  monitoring_collection: 'Monitoring logs and statistics',
  metric_collection: 'Database and Windows metrics',
}
