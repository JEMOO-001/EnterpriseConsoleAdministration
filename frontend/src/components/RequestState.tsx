import { CircleAlert, RefreshCw } from 'lucide-react'

export function RequestState({
  loading,
  error,
  hasData = false,
}: {
  loading: boolean
  error: Error | null
  hasData?: boolean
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
