import { CircleAlert, RefreshCw } from 'lucide-react'

export function OperationsState({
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
          <strong>Console operation unavailable</strong>
          <p>{error.message}</p>
          <p>Check the Console connection, sign-in, and storage status, then retry.</p>
          {hasData ? <p>The records below are from the last successful read.</p> : null}
        </div>
      </div>
    )
  if (loading)
    return (
      <p className="request-loading" role="status">
        <RefreshCw size={16} className="spin" /> Reading Console records…
      </p>
    )
  return null
}
