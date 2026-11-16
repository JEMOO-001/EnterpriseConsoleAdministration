import { CircleAlert, RefreshCw } from 'lucide-react'

export function RequestState({
  loading,
  error,
  hasData = false,
  onRetry,
}: {
  loading: boolean
  error: Error | null
  hasData?: boolean
  /**
   * When given, the error notice gains a "Try again" button that runs it.
   * Callers that omit it keep the previous behaviour (no retry action).
   */
  onRetry?: () => void
}) {
  if (error)
    return (
      <div className="error-notice" role="alert">
        <CircleAlert size={20} />
        <div>
          <strong>Request unavailable</strong>
          <p>{error.message}</p>
          <p>Check the Portal connection and identity, then retry.</p>
          {hasData ? (
            <p>The results below are retained from the last successful inspection.</p>
          ) : null}
          {onRetry ? (
            <p>
              <button type="button" className="easy-button easy-button-secondary" onClick={onRetry}>
                Try again
              </button>
            </p>
          ) : null}
        </div>
      </div>
    )
  if (loading)
    return (
      <p className="request-loading" role="status">
        <RefreshCw size={16} className="spin" />
        Reading Portal evidence…
      </p>
    )
  return null
}
