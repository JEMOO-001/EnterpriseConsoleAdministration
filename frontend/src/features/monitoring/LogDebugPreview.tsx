import { useEffect, useId, useState } from 'react'
import { Link } from 'react-router-dom'
import type { LogDebugPreview as Preview, LogDebugResponse } from '../../api/log-debug'
import { operationTime } from '../operations/format'

export function LogDebugPreview({
  result,
  disabled,
  attempted,
  onApply,
}: {
  result: LogDebugResponse<Preview>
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
    <div className="log-debug-review">
      <h5>Review this change</h5>
      <p>
        {data.impact}. Change <strong>{data.previous_level}</strong> to <strong>FINE</strong>.
        Recovery is scheduled for 15 minutes after admission. Verify restoration in saved status; a
        failed or uncertain request may need manual recovery.
      </p>
      <dl className="operations-facts">
        <div>
          <dt>Log directory</dt>
          <dd>Preserved</dd>
        </div>
        <div>
          <dt>Retention</dt>
          <dd>{data.max_log_file_age_days} days, preserved</dd>
        </div>
        {data.max_error_reports_count !== null ? (
          <div>
            <dt>Error-report limit per machine</dt>
            <dd>{data.max_error_reports_count}, preserved</dd>
          </div>
        ) : null}
        <div>
          <dt>Preview expires</dt>
          <dd>{operationTime(data.expires_at)}</dd>
        </div>
      </dl>
      {expired && !attempted ? (
        <p role="status">This preview expired. Read a new preview before applying.</p>
      ) : null}
      <label className="log-debug-confirmation" htmlFor={confirmationId}>
        <input
          id={confirmationId}
          type="checkbox"
          checked={confirmed}
          disabled={disabled || expired || attempted}
          onChange={(event) => setConfirmed(event.target.checked)}
        />
        I have reviewed this source-wide change and its recovery requirements.
      </label>
      <button
        className="button button-primary"
        type="button"
        disabled={disabled || expired || attempted || !confirmed}
        onClick={() => void onApply()}
      >
        {attempted ? 'Apply already requested' : 'Apply FINE for 15 minutes'}
      </button>
      {traceId ? (
        <p>
          <Link to={`/traces/${traceId}`}>Open preview trace</Link>
        </p>
      ) : null}
    </div>
  )
}
