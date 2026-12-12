import type { LogInspection } from '../../api/monitoring'
import { operationTime } from '../operations/format'
import { SourceEvidence } from './SourceEvidence'
import { LogReferences } from './LogReferences'

export function LogResults({ inspection }: { inspection: LogInspection }) {
  const { result } = inspection
  return (
    <>
      <p className="monitoring-meta">
        {result.target} · {operationTime(inspection.from_time)} to{' '}
        {operationTime(inspection.to_time)} · {result.scanned} scanned · {result.logs.length}{' '}
        matched · {inspection.scope}
      </p>
      <p className="monitoring-meta">
        Captured code selection: {inspection.applied_codes || 'none'}. Native codes are specific to
        their source; matching numbers do not establish a relationship or cause.
      </p>
      <SourceEvidence
        complete={result.complete}
        observations={result.observations}
        limitations={result.limitations}
      />
      {result.logs.length ? (
        <>
          <section className="monitoring-patterns">
            <h3>Observed diagnostic patterns</h3>
            <ul>
              {inspection.patterns.map((group, i) => (
                <li key={i}>
                  <strong>
                    {group.count} observed · {group.level} · {group.source} · Code{' '}
                    {group.code ?? 'not reported'}
                  </strong>
                  <p>{group.message}</p>
                  <span>
                    {operationTime(group.first_at)} to {operationTime(group.last_at)}
                  </span>
                </li>
              ))}
            </ul>
          </section>
          <div
            className="table-scroll"
            role="region"
            tabIndex={0}
            aria-label="Projected log events"
          >
            <table className="probe-table monitoring-log-table">
              <caption>Projected events — original text and subjects are withheld</caption>
              <thead>
                <tr>
                  <th scope="col">Time / severity</th>
                  <th scope="col">Diagnostic summary</th>
                  <th scope="col">Source / private references</th>
                  <th scope="col">Native elapsed</th>
                </tr>
              </thead>
              <tbody>
                {result.logs.map((log) => (
                  <tr key={log.key}>
                    <td>
                      {operationTime(log.time)}
                      <br />
                      <strong>{log.level}</strong> · {log.code ?? 'No code'}
                    </td>
                    <td>
                      {log.message}
                      <p className="muted">
                        {log.pattern_inferred ? 'Pattern inference' : 'Recorded classification'};
                        cause unverified.
                      </p>
                    </td>
                    <td>
                      <LogReferences log={log} />
                    </td>
                    <td>
                      {log.elapsed_value === null
                        ? 'Not reported'
                        : `${log.elapsed_value} ${log.elapsed_unit === 'unverified' ? '(unit unverified)' : log.elapsed_unit}`}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      ) : (
        <section className="empty-state">
          <h3>
            {result.complete ? 'No events matched this query' : 'No matching events were observed'}
          </h3>
          <p>
            {result.complete
              ? 'Try a wider severity selection or another time window. This result does not establish overall system health.'
              : 'Review the source evidence above before treating the result as empty.'}
          </p>
        </section>
      )}
      <section className="inspection-limitations">
        <h3>Interpretation</h3>
        <ul>
          {inspection.interpretation.map((note, index) => (
            <li key={`${index}-${note}`}>{note}</li>
          ))}
        </ul>
      </section>
    </>
  )
}
