import { Link } from 'react-router-dom'
import type { HourEvidencePoint } from './hour-evidence-rows'
import { loggingChangeLabels } from './logging-change-labels'

const utcTime = (value: string) => value.replace('T', ' ').replace(/(?:Z|[+-]00:00)$/, ' UTC')
const axes = {
  native_event_time: 'Native Server event time',
  console_capture_time: 'Console capture time',
  console_recorded_time: 'Console audit recording time',
}

function PointEvidence({ point }: { point: HourEvidencePoint }) {
  if (point.lane === 'server_log')
    return (
      <>
        <p>
          {point.level === 'WARNING' ? 'Warning' : 'Severe'} · Code: {point.code ?? 'Not reported'}
        </p>
        <p>Reported elapsed: {point.elapsed_ms === null ? 'Unknown' : `${point.elapsed_ms} ms`}</p>
        <p>Belongs to the admitted Server/time context; service association is unknown.</p>
      </>
    )
  if (point.lane === 'console_audit')
    return (
      <>
        <p>{loggingChangeLabels[point.stage]}</p>
        <Link to={point.action_path}>Read saved action status</Link>
      </>
    )
  return (
    <>
      <p>
        {point.kind === 'host' ? 'Windows host' : 'Database'} capture ·{' '}
        {point.availability.replaceAll('_', ' ')}
      </p>
      <p>
        {point.source_complete
          ? 'Requested source evidence captured'
          : 'Incomplete source evidence'}
        ; period coverage remains unknown.
      </p>
      {point.kind === 'host' ? (
        <p>CPU: {point.cpu_percent === null ? 'Unknown' : `${point.cpu_percent}%`}</p>
      ) : point.database_values.length ? (
        <ul className="scope-list">
          {point.database_values.map((metric) => (
            <li key={metric.name}>
              {metric.name.replaceAll('_', ' ')}: {metric.exact_value ?? 'Unknown'} {metric.unit} ·{' '}
              {metric.kind === 'counter' ? 'Counter total; no rate' : 'Sample gauge'}
            </li>
          ))}
        </ul>
      ) : (
        <p>No retained database values in this capture.</p>
      )}
    </>
  )
}

export function HourEvidencePointRow({ point }: { point: HourEvidencePoint }) {
  return (
    <tr>
      <th scope="row">{utcTime(point.at)}</th>
      <td>{axes[point.axis]}</td>
      <td>
        <bdi>{point.source}</bdi>
      </td>
      <td>
        <PointEvidence point={point} />
      </td>
      <td>
        {point.lane !== 'metric_capture' ? (
          'Not applicable'
        ) : point.sampled_at === null ? (
          'Not reported'
        ) : (
          <>
            <p>{utcTime(point.sampled_at)}</p>
            <p>
              {point.sample_outside_hour
                ? 'Outside the selected UTC hour'
                : 'Within the selected UTC hour'}
            </p>
          </>
        )}
      </td>
    </tr>
  )
}
