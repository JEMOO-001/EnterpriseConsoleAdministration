import { useId, useState } from 'react'
import type { JobAttemptHistory, JobNoticeAttempt } from '../../api/job-attempts'
import type { JobNoticeAction, JobNoticesController } from './job-notices-controller'
import { jobKindNames } from '../../api/job-failures'

export function JobNoticeAttempts({
  controller,
  history,
  inspected,
  action,
  busy,
}: {
  controller: JobNoticesController
  history: JobAttemptHistory | null
  inspected: JobNoticeAttempt | null
  action: JobNoticeAction | null
  busy: boolean
}) {
  const input = useId(),
    [reference, setReference] = useState('')
  const blocked =
    busy ||
    !!(action && inspected && (action.family !== 'notice' || action.preview.id !== inspected.id))
  return (
    <section className="operations-record" aria-labelledby={input + '-heading'}>
      <h2 id={input + '-heading'}>Earlier job notice save requests</h2>
      <p>
        Requests accepted for recording by this version remain available after receipt cleanup and
        new sign-in, even when the notice save could not be verified. Older or unreachable requests
        may have no journal entry. Missing evidence never proves that a request was not saved.
      </p>
      <p>
        Up to 1,250 permanent requests per account and 12,500 across the Console. Valid notice saves
        remain available when recording is full, without new request history. Older, unreachable or
        unrecorded requests may be absent; absence never proves a save did not commit. Existing
        records remain readable. Maintenance and other alert actions use their separate histories.
      </p>
      <button
        type="button"
        className="button button-secondary"
        disabled={busy}
        onClick={() => void controller.attempts(0)}
      >
        Load earlier save requests
      </button>
      <form
        onSubmit={(event) => {
          event.preventDefault()
          if (!busy && /^[0-9a-f]{32}$/.test(reference)) void controller.inspectAttempt(reference)
        }}
      >
        <label htmlFor={input}>Original notice request reference</label>
        <input
          id={input}
          value={reference}
          disabled={busy}
          autoComplete="off"
          spellCheck={false}
          onChange={(event) => {
            setReference(event.target.value)
            controller.clearAttemptInspection()
          }}
        />
        <button
          type="submit"
          className="button button-secondary"
          disabled={busy || !/^[0-9a-f]{32}$/.test(reference)}
        >
          Read original request
        </button>
      </form>
      {history && (
        <>
          {history.limited && (
            <p className="inspection-warning">
              Some request evidence could not be verified. Those outcomes remain unknown.
            </p>
          )}
          {history.records.length ? (
            <ul className="reference-list">
              {history.records.map((record) => (
                <li key={record.id}>
                  <button
                    type="button"
                    className="text-button"
                    disabled={busy}
                    onClick={() => void controller.inspectAttempt(record.id)}
                  >
                    {jobKindNames[record.proposal.job.kind]} ·{' '}
                    {record.outcome ? 'Confirmed saved' : 'Outcome unknown'} ·{' '}
                    {new Date(record.requested_at).toLocaleString()}
                  </button>
                  <code>{record.id}</code>
                </li>
              ))}
            </ul>
          ) : (
            <p>No verified request is shown on this page. This is not proof of an absent commit.</p>
          )}
          <div className="detail-actions">
            {history.start > 0 && (
              <button
                type="button"
                className="button button-secondary"
                disabled={busy}
                onClick={() => void controller.attempts(history.start - 20)}
              >
                Previous requests
              </button>
            )}
            {history.next_start !== -1 && (
              <button
                type="button"
                className="button button-secondary"
                disabled={busy}
                onClick={() => void controller.attempts(history.next_start)}
              >
                Older requests
              </button>
            )}
          </div>
        </>
      )}
      {inspected && (
        <div className="operations-evidence">
          <h3>
            {inspected.outcome
              ? 'Confirmed saved notice request'
              : 'Notice request outcome unknown'}
          </h3>
          <p>
            Reference <code>{inspected.id}</code> · Job <code>{inspected.proposal.job.id}</code>
          </p>
          <p>
            {jobKindNames[inspected.proposal.job.kind]} · Recorded request{' '}
            {new Date(inspected.requested_at).toLocaleString()}
          </p>
          {inspected.outcome ? (
            <p>
              {inspected.outcome.result!.inbox
                ? 'Private inbox entry recorded.'
                : 'Notification suppressed; failure recorded.'}
            </p>
          ) : (
            <p className="inspection-warning">
              This confirms only that the original request was recorded. It does not establish a
              completed save, a failure to save, current health or permission to resend.
            </p>
          )}
          <button
            type="button"
            className="button button-secondary"
            disabled={blocked}
            onClick={() => controller.restoreAttempt(inspected)}
          >
            Restore reference for status checks
          </button>
          <p className="check-meta">
            Restoration sends no save request and restores no confirmation. Close another known view
            first; an unresolved current request cannot be replaced.
          </p>
        </div>
      )}
    </section>
  )
}
