import type { IisFile } from '../../api/hosts'

export function IisResults({ files, checkedAt }: { files: IisFile[]; checkedAt: string }) {
  return (
    <section className="monitoring-evidence" aria-label="IIS observations">
      <h3>IIS diagnostic events</h3>
      <p className="monitoring-meta">Agent sample: {new Date(checkedAt).toLocaleString()}</p>
      <p>
        Readings cover the bounded input of explicitly configured W3C files. Source paths, client
        identities and request URLs are withheld. Status patterns describe symptoms.
      </p>
      {files.map((file) => (
        <section className="usage-series" key={file.resource_id}>
          <h4>
            {file.resource_id} · {file.completeness}
          </h4>
          <p>
            Scanned: {file.bytes_read.toLocaleString()} bytes · Rows seen:{' '}
            {file.rows_seen.toLocaleString()} · Projected events: {file.records.length}
          </p>
          {file.issues.map((issue) => (
            <p key={issue.code}>{issue.message}</p>
          ))}
          {file.records.length ? (
            <details>
              <summary>Show {file.records.length} projected IIS events</summary>
              <div
                className="table-scroll"
                role="region"
                tabIndex={0}
                aria-label="IIS event values"
              >
                <table className="probe-table usage-points-table">
                  <caption>
                    Native UTC timestamps and milliseconds. Events are bounded source observations.
                  </caption>
                  <thead>
                    <tr>
                      <th scope="col">Time</th>
                      <th scope="col">Duration (ms)</th>
                      <th scope="col">HTTP status</th>
                      <th scope="col">Substatus / Win32</th>
                      <th scope="col">Symptoms</th>
                    </tr>
                  </thead>
                  <tbody>
                    {file.records.map((record, index) => (
                      <tr key={`${record.timestamp}-${index}`}>
                        <td>
                          {new Date(record.timestamp).toLocaleString(undefined, {
                            timeZone: 'UTC',
                          })}{' '}
                          UTC
                        </td>
                        <td>{record.duration_ms ?? 'Not reported'}</td>
                        <td>{record.status ?? 'Not reported'}</td>
                        <td>
                          {record.substatus ?? 'Not reported'} /{' '}
                          {record.win32_status ?? 'Not reported'}
                        </td>
                        <td>
                          {record.symptoms.map((value) => value.replaceAll('_', ' ')).join(', ') ||
                            'No fixed symptom pattern'}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </details>
          ) : (
            <p>
              No IIS events observed within this file read. Review its coverage before drawing a
              conclusion.
            </p>
          )}
        </section>
      ))}
      {!files.length ? <p>No IIS file evidence returned.</p> : null}
    </section>
  )
}
