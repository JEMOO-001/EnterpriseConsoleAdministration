import type { EvidenceState, WindowsMetrics } from '../../api/hosts'

function gigabytes(bytes: number | null) {
  return bytes === null
    ? 'Not reported'
    : `≈ ${(bytes / 2 ** 30).toLocaleString(undefined, { maximumFractionDigits: 2 })} GiB`
}
export function EvidenceNotes({ evidence }: { evidence: EvidenceState }) {
  return (
    <>
      <p>{evidence.completeness}</p>
      {evidence.issues.map((issue) => (
        <p key={issue.code}>{issue.message}</p>
      ))}
    </>
  )
}

export function WindowsResults({ result }: { result: WindowsMetrics }) {
  return (
    <section className="monitoring-evidence" aria-label="Windows observations">
      <h3>Windows metrics</h3>
      <p className="monitoring-meta">
        Agent sample: {new Date(result.checked_at).toLocaleString()}
      </p>
      <h4>CPU utilization</h4>
      <p>
        {result.cpu.utilization_percent === null
          ? 'Not reported'
          : `${result.cpu.utilization_percent.toLocaleString(undefined, { maximumFractionDigits: 1 })}%`}{' '}
        · Sample interval:{' '}
        {result.cpu.window_seconds === null
          ? 'Not reported'
          : `${result.cpu.window_seconds} seconds`}
      </p>
      <EvidenceNotes evidence={result.cpu} />
      <h4>Memory</h4>
      <p>
        Total: {gigabytes(result.memory.total_bytes)} · Available:{' '}
        {gigabytes(result.memory.available_bytes)} · Used: {gigabytes(result.memory.used_bytes)}
      </p>
      <EvidenceNotes evidence={result.memory} />
      <h4>Configured disks</h4>
      {result.disks.length ? (
        <ul className="monitoring-observations">
          {result.disks.map((disk) => (
            <li key={disk.resource_id}>
              <strong>{disk.resource_id}</strong>
              <p>
                Total: {gigabytes(disk.total_bytes)} · Free: {gigabytes(disk.free_bytes)} · Used:{' '}
                {gigabytes(disk.used_bytes)}
              </p>
              <EvidenceNotes evidence={disk} />
            </li>
          ))}
        </ul>
      ) : (
        <p>No disk evidence returned. Configure explicit disk sources on the agent.</p>
      )}
      <p>
        Memory and disk values are converted from native bytes and rounded to GiB. These readings do
        not establish host health.
      </p>
    </section>
  )
}
