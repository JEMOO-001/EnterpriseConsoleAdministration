import { Link } from 'react-router-dom'
import { useConsoleSession } from './session-context'

export function AccountAction() {
  const session = useConsoleSession()
  if (session.changing || session.pending)
    return <span className="account-action">Connecting…</span>
  const identity = session.error ? null : session.status?.identity
  return (
    <Link
      className="account-action"
      to={identity ? '/settings' : '/signin'}
      aria-label={identity ? `Connection settings for ${identity.username}` : 'Sign in to Portal'}
    >
      {identity ? (
        <>
          <span className="account-prefix">Signed in: </span>
          {identity.username}
        </>
      ) : session.status?.state === 'expired' ? (
        'Sign in again'
      ) : (
        'Sign in'
      )}
    </Link>
  )
}
