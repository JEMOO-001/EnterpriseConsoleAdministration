import { useState } from 'react'
import { Link, Outlet } from 'react-router-dom'
import { useConsoleSession } from './session-context'

export function ReadSessionBoundary() {
  const session = useConsoleSession()
  const [error, setError] = useState<string | null>(null)
  if (session.changing || session.pending)
    return <p role="status">Checking the Console connection…</p>
  if (session.error)
    return (
      <section className="connection-message">
        <h1>Connection unavailable</h1>
        <p role="alert">{session.error.message}</p>
        <button className="button button-primary" onClick={session.retry}>
          Try again
        </button>
      </section>
    )
  if (session.status?.state === 'expired')
    return (
      <section className="connection-message">
        <h1>Your Console session ended</h1>
        <p>
          Sign in again to inspect content available to your Portal account, or continue with public
          content.
        </p>
        {error ? <p role="alert">{error}</p> : null}
        <div className="detail-actions">
          <Link className="button button-primary" to="/signin">
            Sign in again
          </Link>
          <button
            className="button button-secondary"
            onClick={() => {
              setError(null)
              void session.useAnonymous().catch((failure: Error) => setError(failure.message))
            }}
          >
            Continue anonymously
          </button>
        </div>
      </section>
    )
  return session.canRead ? <Outlet /> : <p role="status">Checking the Console connection…</p>
}
