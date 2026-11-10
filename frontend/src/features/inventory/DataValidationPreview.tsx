import { useEffect, useId, useState } from 'react'
import { Link } from 'react-router-dom'
import type {
  DataValidationPreview as Preview,
  DataValidationResponse,
} from '../../api/data-validation'
import { operationTime } from '../operations/format'

export function DataValidationPreview({
  result,
  target,
  kindLabel,
  disabled,
  attempted,
  onApply,
}: {
  result: DataValidationResponse<Preview>
  target: string
  kindLabel: string | null
  disabled: boolean
  attempted: boolean
  onApply: () => Promise<void>
}) {
  const { data, traceId } = result
  const confirmationId = useId()
  const [confirmed, setConfirmed] = useState(false)
  const [expired, setExpired] = useState(() => Date.now() >= Date.parse(data.expires_at))
  useEffect(() => {
    const timer = window.setTimeout(
      () => setExpired(true),
      Math.max(0, Date.parse(data.expires_at) - Date.now()),
    )
    return () => window.clearTimeout(timer)
  }, [data.expires_at])
  return (
    <div className="data-validation-review">
      <h4>Review this request</h4>
      <p>{data.native_request}</p>
      <dl className="operations-facts">
        <div>
          <dt>Target</dt>
          <dd>{target}</dd>
        </div>
        {kindLabel ? (
          <div>
            <dt>Store kind</dt>
            <dd>{kindLabel}</dd>
          </div>
        ) : null}
        <div>
          <dt>Attempts</dt>
          <dd>One request, no automatic retry</dd>
        </div>
        <div>
          <dt>Time limits</dt>
          <dd>
            The Console waits up to {data.request_timeout_seconds} seconds for the Server and up to{' '}
            {Math.round((data.wait_limit_seconds / 60) * 10) / 10} minutes in total.
          </dd>
        </div>
        <div>
          <dt>Preview expires</dt>
          <dd>{operationTime(data.expires_at)}</dd>
        </div>
      </dl>
      <p className="monitoring-filter-help">
        {data.scope} Cancelling or closing this page does not stop work the Server has started.
      </p>
      {expired && !attempted ? (
        <p role="status">This preview expired. Read a new preview before requesting validation.</p>
      ) : null}
      <label className="data-validation-confirmation" htmlFor={confirmationId}>
        <input
          id={confirmationId}
          type="checkbox"
          checked={confirmed}
          disabled={disabled || expired || attempted}
          onChange={(event) => setConfirmed(event.target.checked)}
        />
        I understand this asks the Server to do validation work once.
      </label>
      <button
        className="button button-primary"
        type="button"
        disabled={disabled || expired || attempted || !confirmed}
        onClick={() => void onApply()}
      >
        {attempted ? 'Validation already requested' : 'Request validation once'}
      </button>
      {traceId ? (
        <p>
          <Link to={`/traces/${traceId}`}>Open preview trace</Link>
        </p>
      ) : null}
    </div>
  )
}
