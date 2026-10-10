import { Link } from 'react-router-dom'
import type { LogSettingsResponse } from '../../api/log-settings'
import { operationTime } from '../operations/format'
import { nativeSettingText } from './native-setting-format'
import { SourceEvidence } from './SourceEvidence'

export function LogSettingsResults({ result }: { result: LogSettingsResponse }) {
  const { report, traceId } = result
  const complete =
    report.outcome === 'read' &&
    report.log_level.state === 'reported' &&
    report.max_log_file_age_days.state === 'reported' &&
    ['reported', 'not_applicable'].includes(report.max_error_reports_count.state)
  return (
    <>
      <p className="monitoring-meta">
        {report.source} · Captured {operationTime(report.checked_at)} ·{' '}
        {report.outcome === 'read'
          ? 'Native settings read completed'
          : 'Native settings unavailable'}
      </p>
      <dl className="operations-facts">
        <div>
          <dt>Logging level</dt>
          <dd>{nativeSettingText(report.log_level)}</dd>
        </div>
        <div>
          <dt>Native log retention</dt>
          <dd>{nativeSettingText(report.max_log_file_age_days, 'days')}</dd>
        </div>
        <div>
          <dt>Server error-report limit per machine</dt>
          <dd>{nativeSettingText(report.max_error_reports_count, 'reports')}</dd>
        </div>
      </dl>
      <p className="monitoring-filter-help">
        These are captured settings. They do not establish available log history, complete event
        coverage or system health.
      </p>
      {traceId ? <Link to={`/traces/${traceId}`}>Open this Console read trace</Link> : null}
      <SourceEvidence
        complete={complete}
        observations={report.observations}
        limitations={report.limitations}
      />
    </>
  )
}
