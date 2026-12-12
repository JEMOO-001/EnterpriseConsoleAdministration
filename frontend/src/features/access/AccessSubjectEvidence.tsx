import { Link } from 'react-router-dom'
import type { AccessSubject } from '../../api/content-types'

export function AccessSubjectEvidence({ subject }: { subject: AccessSubject }) {
  const profileUrl = `/users/detail?${new URLSearchParams({ username: subject.username })}`
  return (
    <section className="access-subject" aria-labelledby="access-subject">
      <div className="section-heading reference-heading">
        <h2 id="access-subject">Selected user evidence</h2>
        {subject.status === 'observed' ? <Link to={profileUrl}>Inspect user profile</Link> : null}
      </div>
      <p className="access-subject-name">{subject.username}</p>
      {subject.status === 'observed' ? (
        <>
          <dl className="access-subject-facts">
            <div>
              <dt>Account state</dt>
              <dd>
                {subject.disabled === null
                  ? 'Not reported'
                  : subject.disabled
                    ? 'Reported disabled'
                    : 'Reported enabled'}
              </dd>
            </div>
            <div>
              <dt>Organization ID</dt>
              <dd>{subject.org_id ?? 'Not reported'}</dd>
            </div>
            <div>
              <dt>Memberships compared</dt>
              <dd>
                {subject.group_count === null
                  ? 'Not reported'
                  : subject.groups_truncated
                    ? `${subject.group_count} usable groups · limited evidence`
                    : subject.group_count}
              </dd>
            </div>
          </dl>
          {subject.disabled ? (
            <p className="access-account-warning" role="status">
              Portal reports this account as disabled. Review its account state before testing a
              signed-in session.
            </p>
          ) : null}
        </>
      ) : (
        <p className="access-subject-message">
          {subject.status === 'not_checked'
            ? 'Sign in to inspect the memberships visible to your Portal account.'
            : 'The selected user’s profile could not be inspected with your current Portal account.'}
        </p>
      )}
      <ul className="inspection-notes">
        {subject.notes.map((note, index) => (
          <li key={`${index}-${note}`}>{note}</li>
        ))}
      </ul>
      {subject.checked_at ? (
        <p className="check-meta">
          User evidence checked {new Date(subject.checked_at).toLocaleString()}.
        </p>
      ) : null}
    </section>
  )
}
