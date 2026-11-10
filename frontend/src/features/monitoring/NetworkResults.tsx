import {
  type NetworkCounterName,
  type NetworkInterface,
  networkCounter,
  networkCounterNames,
} from '../../api/host-network'
import { EvidenceNotes } from './WindowsResults'

const labels: Record<NetworkCounterName, string> = {
  received_bytes: 'Received bytes',
  sent_bytes: 'Sent bytes',
  receive_error_packets: 'Receive error packets',
  transmit_error_packets: 'Transmit error packets',
  receive_discard_packets: 'Receive discard packets',
  transmit_discard_packets: 'Transmit discard packets',
}

export function NetworkResults({
  interfaces,
  sampledAt,
}: {
  interfaces: NetworkInterface[]
  sampledAt: string
}) {
  return (
    <section className="monitoring-evidence" aria-label="Network interface observations">
      <h3>Configured network interfaces</h3>
      <p className="monitoring-meta">
        Windows sample: {new Date(sampledAt).toLocaleString()} ·{' '}
        {interfaces.length
          ? `Scope: ${interfaces.length} explicitly configured ${interfaces.length === 1 ? 'interface' : 'interfaces'} returned`
          : 'Network interface scope and evidence were not reported'}
      </p>
      {interfaces.length ? (
        <div
          className="table-scroll"
          role="region"
          tabIndex={0}
          aria-label="Network interface counters"
        >
          <table className="probe-table">
            <caption>
              Native cumulative counter observations. Reset time and counter lifetime are unknown;
              values are not rates and must not be summed across interfaces.
            </caption>
            <thead>
              <tr>
                <th scope="col">Interface alias</th>
                {networkCounterNames.map((name) => (
                  <th scope="col" key={name}>
                    {labels[name]}
                  </th>
                ))}
                <th scope="col">Source evidence</th>
              </tr>
            </thead>
            <tbody>
              {interfaces.map((item) => (
                <tr key={item.resource_id}>
                  <th scope="row">{item.resource_id}</th>
                  {networkCounterNames.map((name) => (
                    <td key={name}>{networkCounter(item[name])}</td>
                  ))}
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
          No network interface evidence returned. Interfaces are never discovered automatically;
          configure explicit interfaces on the agent.
        </p>
      )}
      <p>
        These observations do not establish packet loss, utilization, a host total, health or a
        cause.
      </p>
    </section>
  )
}

export function NetworkCaptureList({ interfaces }: { interfaces: NetworkInterface[] }) {
  if (!interfaces.length) return <p>Network interface evidence: not reported in this capture.</p>
  return (
    <ul className="scope-list" aria-label="Retained network interface counters">
      {interfaces.map((item) => (
        <li key={item.resource_id}>
          {item.resource_id} · {item.completeness} · received {networkCounter(item.received_bytes)}{' '}
          bytes · sent {networkCounter(item.sent_bytes)} bytes · errors in/out{' '}
          {networkCounter(item.receive_error_packets)}/{networkCounter(item.transmit_error_packets)}{' '}
          · discards in/out {networkCounter(item.receive_discard_packets)}/
          {networkCounter(item.transmit_discard_packets)} packets · native cumulative counters, not
          rates
        </li>
      ))}
    </ul>
  )
}
