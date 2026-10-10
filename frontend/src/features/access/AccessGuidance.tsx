export function AccessGuidance() {
  return (
    <section className="access-guidance">
      <h2>What access do you need to establish?</h2>
      <p>
        Choose the user and the application or feature layer. The investigation follows visible
        dependencies and identifies sharing restrictions, matching groups and missing evidence.
      </p>
      <p>
        For full feature access, also verify the required operation—view, query, add, update, delete
        or export—with the user’s own session. Layer capabilities, editing rules, ownership, account
        privileges and network access can still restrict an operation.
      </p>
      <p>
        <strong>Portal changes are not available here yet.</strong> This Console currently
        investigates sharing. A future change workflow must preview the affected items and groups,
        check your authority, apply the supported Portal change, record it and recheck the result.
      </p>
    </section>
  )
}
