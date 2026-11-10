import {
  type DiskLatencyVolume,
  latencyText,
  operationCount,
  windowText,
} from '../../api/host-disk-latency'
import { EvidenceNotes } from './WindowsResults'

export function DiskLatencyResults({
  volumes,
  sampledAt,
}: {
  volumes: DiskLatencyVolume[]
  sampledAt: string
}) {
  return (
    <section className="monitoring-evidence" aria-label="Disk latency observations">
      <h3>Configured disk latency</h3>
      <p className="monitoring-meta">
        Windows sample: {new Date(sampledAt).toLocaleString()} ·{' '}
        {volumes.length
          ? `Scope: ${volumes.length} explicitly configured local ${volumes.length === 1 ? 'volume' : 'volumes'} returned`
          : 'Disk latency scope and evidence were not reported'}
      </p>
      {volumes.length ? (
        <div className="table-scroll" role="region" tabIndex={0} aria-label="Disk latency means">
          <table className="probe-table">
            <caption>
              Observed native counter-delta means per completed operation between two agent samples;
              the window ends during this Windows sample. Unknown can mean no completed operations,
              a first, stale, short or reset sample, a changed volume, or an unavailable or
              unsupported source; each row&apos;s notes give the reason. Reads, writes and volumes
              are never averaged together.
            </caption>
            <thead>
              <tr>
                <th scope="col">Volume alias</th>
                <th scope="col">Observed window</th>
                <th scope="col">Reads completed</th>
                <th scope="col">Mean read latency</th>
                <th scope="col">Writes completed</th>
                <th scope="col">Mean write latency</th>
                <th scope="col">Source evidence</th>
              </tr>
            </thead>
            <tbody>
              {volumes.map((item) => (
                <tr key={item.resource_id}>
                  <th scope="row">{item.resource_id}</th>
                  <td>{windowText(item.window_seconds)}</td>
                  <td>{operationCount(item.completed_reads)}</td>
                  <td>{latencyText(item.read_latency_ms)}</td>
                  <td>{operationCount(item.completed_writes)}</td>
                  <td>{latencyText(item.write_latency_ms)}</td>
                  <td>
                    <EvidenceNotes evidence={item} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <p>
          No disk latency evidence returned. Volumes are never discovered automatically; configure
          explicit local volumes on the agent.
        </p>
      )}
      <p>
        Partial evidence is incomplete, not unhealthy, and complete evidence only means the numbers
        passed validation. Matching volume identity and increasing counters cannot exclude a hidden
        counter reset or remapping. These observations do not establish coverage of all I/O,
        physical-disk identity, saturation, health or a cause.
      </p>
    </section>
  )
}

export function DiskLatencyCaptureList({ volumes }: { volumes: DiskLatencyVolume[] }) {
  if (!volumes.length) return <p>Disk latency evidence: not reported in this capture.</p>
  return (
    <ul className="scope-list" aria-label="Retained disk latency means">
      {volumes.map((item) => (
        <li key={item.resource_id}>
          {item.resource_id} · {item.completeness} · window {windowText(item.window_seconds)} ·
          reads {operationCount(item.completed_reads)} at {latencyText(item.read_latency_ms)} ·
          writes {operationCount(item.completed_writes)} at {latencyText(item.write_latency_ms)}
          {item.issues.length ? ` · ${item.issues.map((issue) => issue.message).join(' ')}` : ''}
          {' · observed counter-delta means, not health'}
        </li>
      ))}
    </ul>
  )
}
