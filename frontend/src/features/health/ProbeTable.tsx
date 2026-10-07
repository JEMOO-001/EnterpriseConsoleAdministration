import { useState } from 'react'
import { ChevronDown, ChevronUp, ExternalLink } from 'lucide-react'
import type { ProbeResult } from '../../api/types'
import { StatusBadge } from '../../components/StatusBadge'

function ProbeRow({ check }: { check: ProbeResult }) {
  const [expanded, setExpanded] = useState(check.status !== 'healthy')
  return (
    <>
      <tr>
        <td>
          <strong>{check.name}</strong>
          <span className="table-secondary">{check.layer}</span>
        </td>
        <td>
          <StatusBadge status={check.status} />
        </td>
        <td className="numeric">
          {check.duration_ms.toLocaleString()}
          <span className="table-unit"> ms</span>
        </td>
        <td className="numeric">{check.http_status ?? '—'}</td>
        <td className="table-action">
          <button
            className="text-button"
            aria-expanded={expanded}
            aria-label={`Evidence for ${check.name}`}
            aria-controls={`evidence-${check.id}`}
            onClick={() => setExpanded(!expanded)}
          >
            Evidence{expanded ? <ChevronUp size={15} /> : <ChevronDown size={15} />}
          </button>
        </td>
      </tr>
      {expanded ? (
        <tr className="evidence-row" id={`evidence-${check.id}`}>
          <td colSpan={5}>
            <div className="evidence-content">
              <div>
                <p>{check.message}</p>
                {check.next_step ? (
                  <p className="next-step">
                    <strong>Next step:</strong> {check.next_step}
                  </p>
                ) : null}
                <a
                  className="endpoint-link"
                  href={`${check.endpoint}?f=json`}
                  target="_blank"
                  rel="noreferrer"
                >
                  {check.endpoint}
                  <ExternalLink size={12} />
                </a>
              </div>
              <div className="evidence-meta">
                <span>Checked {new Date(check.checked_at).toLocaleTimeString()}</span>
                {check.error_class ? <code>{check.error_class}</code> : null}
              </div>
            </div>
          </td>
        </tr>
      ) : null}
    </>
  )
}
export function ProbeTable({ checks }: { checks: ProbeResult[] }) {
  return (
    <div className="table-scroll">
      <table className="probe-table">
        <caption className="sr-only">Observed Portal endpoint health checks</caption>
        <thead>
          <tr>
            <th scope="col">Component / endpoint</th>
            <th scope="col">Status</th>
            <th scope="col" className="numeric">
              Response time
            </th>
            <th scope="col" className="numeric">
              HTTP
            </th>
            <th scope="col">
              <span className="sr-only">Evidence</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {checks.map((check) => (
            <ProbeRow key={check.id} check={check} />
          ))}
        </tbody>
      </table>
    </div>
  )
}
