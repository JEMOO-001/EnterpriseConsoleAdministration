import { Link } from 'react-router-dom'
import type { useHealthRefresh } from './useHealthRefresh'

export function HealthRefreshAction({
  signedIn,
  refresh,
  label = 'Check again ↻',
}: {
  signedIn: boolean
  refresh: ReturnType<typeof useHealthRefresh>
  label?: string
}) {
  if (!signedIn) {
    return (
      <Link to="/signin" className="easy-button easy-button-secondary">
        Sign in to run checks
      </Link>
    )
  }

  return (
    <div className="easy-refresh-action">
      <button
        type="button"
        className="easy-button easy-button-secondary"
        disabled={refresh.isPending || refresh.remaining > 0}
        onClick={() => refresh.mutate()}
      >
        {refresh.isPending
          ? 'Checking…'
          : refresh.remaining > 0
            ? `Check again in ${refresh.remaining}s`
            : label}
      </button>
      {refresh.error ? (
        <p className="easy-error" role="alert">
          {refresh.error.message}
        </p>
      ) : null}
    </div>
  )
}
