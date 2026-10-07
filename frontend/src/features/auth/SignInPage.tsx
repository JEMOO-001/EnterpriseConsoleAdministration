import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { PageHeading } from '../../components/PageHeading'
import { useConsoleSession } from './session-context'
import { SignInForm } from './SignInForm'

export function SignInPage() {
  const session = useConsoleSession()
  const navigate = useNavigate()
  const [error, setError] = useState<string | null>(null)
  return (
    <>
      <PageHeading
        title={session.status?.identity ? 'Switch Portal account' : 'Sign in to Portal'}
        description="Inspect the items and configuration your Portal account is allowed to read."
      />
      <section className="sign-in-section" aria-label="Portal connection">
        <h2>Portal username and password</h2>
        <p className="auth-target">{session.status?.portal_url ?? 'Loading configured Portal…'}</p>
        {session.status?.identity ? (
          <p>
            Currently signed in as <strong>{session.status.identity.username}</strong>.
          </p>
        ) : null}
        {session.error ? (
          <>
            <p role="alert">{session.error.message}</p>
            <button className="button button-secondary" onClick={session.retry}>
              Try again
            </button>
          </>
        ) : null}
        <SignInForm onSuccess={() => navigate('/content')} />
        <p className="auth-help">
          The Console keeps the Portal token on the backend and clears the password after submitting
          it. Sessions end after 15 minutes of inactivity and last at most one hour.
        </p>
        {error ? <p role="alert">{error}</p> : null}
        <button
          className="text-button"
          disabled={session.changing || session.pending || Boolean(session.error)}
          onClick={() => {
            setError(null)
            void session
              .useAnonymous()
              .then(() => navigate('/content'))
              .catch((failure: Error) => setError(failure.message))
          }}
        >
          Continue with public content
        </button>
      </section>
      <p className="auth-footnote">
        This connection supports built-in Portal accounts. Console sign-out ends this Console
        session; your separate Portal browser session is managed by Portal.{' '}
        <Link to="/settings">View connection settings</Link>.
      </p>
    </>
  )
}
