import type { LogSettingsResponse } from '../../api/log-settings.ts'

export function currentLogSettings(
  query: {
    status: 'pending' | 'success' | 'error'
    isFetching: boolean
    data: LogSettingsResponse | undefined
  },
  verified: boolean,
  source: string,
) {
  return verified &&
    source &&
    query.status === 'success' &&
    !query.isFetching &&
    query.data?.report.source === source
    ? query.data
    : undefined
}
