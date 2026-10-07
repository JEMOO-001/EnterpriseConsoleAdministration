import { useState } from 'react'
import { Link } from 'react-router-dom'
import { useConsoleSession } from './session-context'

export function ConnectionDetails() {
  const session = useConsoleSession()
  const [error, setError] = useState<string | null>(null)
  const identity = session.status?.identity
  return (
    <section className="settings-section">
      <h2>Console connection</h2>
      {session.pending || session.changing ? <p role="status">Checking the connection…</p> : null}
      {session.error ? (
        <>
          <p role="alert">{session.error.message}</p>
          <button className="button button-secondary" onClick={session.retry}>
            Try again
          </button>
        </>
      ) : null}
      {session.status && !session.changing && !session.error ? (
        <>
          <dl className="settings-list">
            <div>
              <dt>Access</dt>
              <dd>
                {session.status.state === 'authenticated'
                  ? 'Signed in to Portal'
                  : session.status.state === 'expired'
                    ? 'Session expired'
                    : 'Anonymous · public content'}
              </dd>
            </div>
            {identity ? (
              <>
                <div>
                  <dt>Verified account</dt>
                  <dd>
                    {identity.full_name || identity.username}
                    <span className="table-secondary">{identity.username}</span>
                  </dd>
                </div>
                <div>
                  <dt>Portal role at sign-in</dt>
                  <dd>{identity.role}</dd>
                </div>
                <div>
                  <dt>Organization ID</dt>
                  <dd>{identity.org_id ?? 'Not reported'}</dd>
                </div>
              </>
            ) : null}
            {session.status.expires_at ? (
              <div>
                <dt>Session expires by</dt>
                <dd>{new Date(session.status.expires_at).toLocaleString()}</dd>
              </div>
            ) : null}
            <div>
              <dt>Idle timeout</dt>
              <dd>
                {session.status.idle_timeout_minutes} minutes. Status checks do not keep the session
                active.
              </dd>
            </div>
          </dl>
          {error ? <p role="alert">{error}</p> : null}
          <div className="detail-actions">
            <Link className="button button-secondary" to="/signin">
              {identity ? 'Switch account' : 'Sign in to Portal'}
            </Link>
            {identity ? (
              <button
                className="button button-secondary"
                disabled={session.changing}
                onClick={() => {
                  setError(null)
                  void session.signOut().catch((failure: Error) => setError(failure.message))
                }}
              >
                Sign out of Console
              </button>
            ) : null}
          </div>
        </>
      ) : null}
    </section>
  )
}
