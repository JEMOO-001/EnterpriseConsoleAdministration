import type { InventoryObservation } from './inventory'
import { boundedSignal, consoleResult } from './session-read.ts'

export type NativeSettingState = 'reported' | 'missing' | 'invalid' | 'not_applicable'
export interface NativeSetting<T> {
  value: T | null
  state: NativeSettingState
}
export interface LogSettingsSnapshot {
  source: string
  checked_at: string
  outcome: 'read' | 'unavailable'
  log_level: NativeSetting<string>
  max_log_file_age_days: NativeSetting<number>
  max_error_reports_count: NativeSetting<number>
  observations: InventoryObservation[]
  limitations: string[]
}
export interface LogSettingsResponse {
  report: LogSettingsSnapshot
  traceId: string | null
}

function validSetting<T>(setting: NativeSetting<T> | undefined, valid: (value: T) => boolean) {
  return Boolean(
    setting &&
    (setting.state === 'reported'
      ? setting.value !== null && valid(setting.value)
      : ['missing', 'invalid', 'not_applicable'].includes(setting.state) && setting.value === null),
  )
}

export const logSettingsApi = {
  read: async (source: string, signal: AbortSignal): Promise<LogSettingsResponse> => {
    const response = await fetch(
      `/api/monitoring/log-settings?${new URLSearchParams({ source })}`,
      {
        signal: boundedSignal(signal),
        headers: { Accept: 'application/json', 'X-Console-Request': '1' },
      },
    )
    const report = await consoleResult<LogSettingsSnapshot>(response)
    const integer = (value: number) => Number.isInteger(value) && value >= 0 && value <= 2147483647
    if (
      report?.source !== source ||
      !['read', 'unavailable'].includes(report.outcome) ||
      !Number.isFinite(Date.parse(report.checked_at)) ||
      !validSetting(report.log_level, (value) =>
        ['OFF', 'SEVERE', 'WARNING', 'INFO', 'FINE', 'VERBOSE', 'DEBUG'].includes(value),
      ) ||
      report.log_level.state === 'not_applicable' ||
      !validSetting(report.max_log_file_age_days, integer) ||
      report.max_log_file_age_days.state === 'not_applicable' ||
      !validSetting(report.max_error_reports_count, integer) ||
      (source === 'Portal'
        ? report.max_error_reports_count.state !== 'not_applicable'
        : report.max_error_reports_count.state === 'not_applicable') ||
      (report.outcome === 'unavailable' &&
        [report.log_level, report.max_log_file_age_days, report.max_error_reports_count].some(
          (setting) => setting.state === 'reported',
        )) ||
      !Array.isArray(report.observations) ||
      !Array.isArray(report.limitations)
    )
      throw new Error('The Console did not return valid logging settings for the selected source.')
    const trace = response.headers.get('X-Console-Trace-ID')
    return { report, traceId: trace && /^[a-f0-9]{32}$/.test(trace) ? trace : null }
  },
}
