export function PrivilegeList({
  privileges,
  truncated,
}: {
  privileges: string[] | null
  truncated: boolean
}) {
  if (privileges === null)
    return <p className="directory-message">Portal did not report privileges in this response.</p>
  if (!privileges.length)
    return <p className="directory-message">No privileges were returned in this observation.</p>
  return (
    <>
      <details className="directory-privileges">
        <summary>Reported privileges ({privileges.length})</summary>
        <ul>
          {privileges.map((privilege) => (
            <li key={privilege}>
              <code>{privilege}</code>
            </li>
          ))}
        </ul>
      </details>
      {truncated ? (
        <p className="inspection-warning" role="status">
          Showing the first 256 returned privileges. Additional entries exceed this inspection
          limit.
        </p>
      ) : null}
    </>
  )
}
