import type { MetricCaptureHistory, MetricCaptureSnapshot } from '../../api/metric-history'
import { databaseValue } from './database-value'
import { NetworkCaptureList } from './NetworkResults'
import { DiskLatencyCaptureList } from './DiskLatencyResults'
import { HandleCaptureLine } from './HandleResults'
import { HostClockCaptureLine } from './HostClockResults'
import { RestartIndicatorCaptureLine, RestartIndicatorNote } from './RestartIndicatorResults'
import { IisPoolCaptureList, IisPoolGuide } from './IisPoolCaptures'

const utcTime = (value: string | null) =>
  value === null
    ? 'Not reported'
    : `${new Date(value).toISOString().replace('T', ' ').replace('Z', '')} UTC`
const number = (value: number | null, unit: string) =>
  value === null
    ? 'Unknown'
    : `${value.toLocaleString('en-US', { maximumFractionDigits: 2 })} ${unit}`

function CaptureValues({ snapshot }: { snapshot: MetricCaptureSnapshot }) {
  if (snapshot.windows) {
    const windows = snapshot.windows
    return (
      <>
        <p>Windows sample: {utcTime(windows.checked_at)}</p>
        <p>
          CPU: {number(windows.cpu.utilization_percent, '%')} · {windows.cpu.completeness}
          {windows.cpu.window_seconds === null
            ? ''
            : ` · ${windows.cpu.window_seconds} s sample window`}
        </p>
        <p>
          Memory used: {number(windows.memory.used_bytes, 'bytes')} of{' '}
          {number(windows.memory.total_bytes, 'bytes')} · {windows.memory.completeness}
        </p>
        <NetworkCaptureList interfaces={windows.network} />
        <DiskLatencyCaptureList volumes={windows.disk_latency} />
        <HandleCaptureLine handles={windows.handles} />
        <RestartIndicatorCaptureLine indicators={windows.restart_indicators} />
        <IisPoolCaptureList pools={snapshot.iis_pools} />
      </>
    )
  }
  // A pool-only capture has native evidence; it is not an empty capture.
  if (snapshot.iis_pools)
    return (
      <>
        <p>Windows evidence: not reported in this capture.</p>
        <IisPoolCaptureList pools={snapshot.iis_pools} />
      </>
    )
  if (snapshot.database_metrics.length)
    return (
      <>
        <p>
          {snapshot.database_engine} · {snapshot.database_scope?.replaceAll('_', ' ')} · Statistics
          reset: {utcTime(snapshot.stats_reset_at)}
        </p>
        <ul className="scope-list">
          {snapshot.database_metrics.map((metric) => (
            <li key={metric.name}>
              {metric.name.replaceAll('_', ' ')}: {databaseValue(metric)} {metric.unit} ·{' '}
              {metric.kind === 'counter' ? 'Source total; no rate' : 'Sample gauge'}
            </li>
          ))}
        </ul>
      </>
    )
  return <p>No retained CPU, memory or database values in this capture.</p>
}

export function MetricCaptureResults({ result }: { result: MetricCaptureHistory }) {
  return (
    <>
      <p className="monitoring-meta">
        {result.source} · {result.kind} · Captures from {utcTime(result.hour_start)} to{' '}
        {utcTime(result.hour_end)} (end excluded). Read {utcTime(result.checked_at)}.
      </p>
      {result.snapshots.length ? (
        <div
          className="table-scroll"
          role="region"
          tabIndex={0}
          aria-label="Retained metric captures"
        >
          <table className="probe-table usage-points-table">
            <caption>
              {result.snapshots.length} retained captures, oldest first. Period coverage is unknown.
            </caption>
            <thead>
              <tr>
                <th scope="col">Console capture (UTC)</th>
                <th scope="col">Native sample and read (UTC)</th>
                <th scope="col">Observed values</th>
                <th scope="col">Source evidence</th>
              </tr>
            </thead>
            <tbody>
              {result.snapshots.map((snapshot) => (
                <tr key={snapshot.id}>
                  <th scope="row">{utcTime(snapshot.collected_at)}</th>
                  <td>
                    Sample: {utcTime(snapshot.sampled_at)}
                    <br />
                    Read: {utcTime(snapshot.checked_at)}
                  </td>
                  <td>
                    <CaptureValues snapshot={snapshot} />
                    {result.kind === 'host' ? (
                      <HostClockCaptureLine clock={snapshot.clock} />
                    ) : null}
                  </td>
                  <td>
                    {snapshot.availability.replaceAll('_', ' ')} ·{' '}
                    {snapshot.source_complete
                      ? 'Requested source evidence observed'
                      : 'Incomplete source evidence'}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <p>
          No private retained captures match this source and capture hour. This does not establish
          normal operation or an absence of activity.
        </p>
      )}
      <ul className="inspection-notes">
        {result.interpretation.map((note, index) => (
          <li key={`${index}-${note}`}>{note}</li>
        ))}
      </ul>
      {/* Captures lack the full host notes, so the fixed restart note is shown once here. */}
      {result.snapshots.some((snapshot) => snapshot.windows?.restart_indicators) ? (
        <RestartIndicatorNote />
      ) : null}
      {result.snapshots.some((snapshot) => snapshot.iis_pools) ? <IisPoolGuide /> : null}
    </>
  )
}
