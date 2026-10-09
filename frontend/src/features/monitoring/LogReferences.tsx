import { Link } from 'react-router-dom'
import type { DiagnosticLog } from '../../api/monitoring'

export function LogReferences({ log }: { log: DiagnosticLog }) {
  const traceId =
    log.target === 'Console' ? log.request_ref?.match(/^trace-([a-fA-F0-9]{32})$/)?.[1] : undefined
  return (
    <>
      {log.source}
      {[log.service_ref, log.machine_ref, log.request_ref].filter(Boolean).map((ref) => (
        <code key={ref}>{ref}</code>
      ))}
      {traceId ? (
        <Link className="inspection-link" to={`/traces/${traceId}`}>
          Inspect recorded operation
        </Link>
      ) : null}
    </>
  )
}
