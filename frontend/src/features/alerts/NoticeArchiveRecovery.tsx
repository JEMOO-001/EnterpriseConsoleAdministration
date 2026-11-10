import { useId, useState } from 'react'
import type { NoticeArchivesController } from './notice-archives-controller'

export function NoticeArchiveRecovery({
  controller,
  state,
}: {
  controller: NoticeArchivesController
  state: ReturnType<NoticeArchivesController['snapshot']>
}) {
  const input = useId(),
    [identifier, setIdentifier] = useState(''),
    [kind, setKind] = useState<'record' | 'request'>('record')
  const inspected = state.inspected,
    outcome = inspected && ('proposal' in inspected ? inspected.outcome : inspected)
  return (
    <section className="operations-record" aria-labelledby={input + '-heading'}>
      <h3 id={input + '-heading'}>Earlier notice archives and requests</h3>
      <p>
        Read only your selected notice type. Confirmed archives and recorded requests are separate
        evidence. Missing, corrupt or unrecorded requests remain unknown. Recording is bounded and
        incomplete at capacity; existing exact records survive new sign-in and receipt cleanup.
      </p>
      <div className="detail-actions">
        <button
          type="button"
          className="button button-secondary"
          disabled={state.busy}
          onClick={() => void controller.history()}
        >
          Load confirmed archives
        </button>
        <button
          type="button"
          className="button button-secondary"
          disabled={state.busy}
          onClick={() => void controller.requests()}
        >
          Load recorded requests
        </button>
      </div>
      {state.history && (
        <div className="operations-evidence">
          <h4>Confirmed archive page</h4>
          {state.history.limited && (
            <p className="inspection-warning">Some archive evidence could not be verified.</p>
          )}
          {state.history.records.length ? (
            <ul className="reference-list">
              {state.history.records.map((record) => (
                <li key={record.id}>
                  <button
                    type="button"
                    className="text-button"
                    disabled={state.busy}
                    onClick={() => void controller.inspect(record.id, 'record')}
                  >
                    {record.records.length} notices ·{' '}
                    {new Date(record.result!.changed_at).toLocaleString()}
                  </button>
                  <code>{record.id}</code>
                </li>
              ))}
            </ul>
          ) : (
            <p>No verified archive is shown on this page.</p>
          )}
          <div className="detail-actions">
            {state.history.start > 0 && (
              <button
                type="button"
                disabled={state.busy}
                className="button button-secondary"
                onClick={() => void controller.history(state.history!.start - 20)}
              >
                Previous archives
              </button>
            )}
            {state.history.next_start !== -1 && (
              <button
                type="button"
                disabled={state.busy}
                className="button button-secondary"
                onClick={() => void controller.history(state.history!.next_start)}
              >
                Older archives
              </button>
            )}
          </div>
        </div>
      )}
      {state.requests && (
        <div className="operations-evidence">
          <h4>Recorded request page</h4>
          {state.requests.limited && (
            <p className="inspection-warning">
              Some original or outcome evidence could not be verified; those outcomes stay unknown.
            </p>
          )}
          {state.requests.records.length ? (
            <ul className="reference-list">
              {state.requests.records.map((record) => (
                <li key={record.id}>
                  <button
                    type="button"
                    className="text-button"
                    disabled={state.busy}
                    onClick={() => void controller.inspect(record.id, 'request')}
                  >
                    {record.outcome ? 'Confirmed archive' : 'Outcome unknown'} ·{' '}
                    {new Date(record.requested_at).toLocaleString()}
                  </button>
                  <code>{record.id}</code>
                </li>
              ))}
            </ul>
          ) : (
            <p>
              No verified request is shown here. An empty page can continue; absence never proves
              noncommit.
            </p>
          )}
          <div className="detail-actions">
            {state.requests.start > 0 && (
              <button
                type="button"
                disabled={state.busy}
                className="button button-secondary"
                onClick={() => void controller.requests(state.requests!.start - 20)}
              >
                Previous requests
              </button>
            )}
            {state.requests.next_start !== -1 && (
              <button
                type="button"
                disabled={state.busy}
                className="button button-secondary"
                onClick={() => void controller.requests(state.requests!.next_start)}
              >
                Older requests
              </button>
            )}
          </div>
        </div>
      )}
      <form
        onSubmit={(event) => {
          event.preventDefault()
          if (!state.busy && /^[0-9a-f]{32}$/.test(identifier))
            void controller.inspect(identifier, kind)
        }}
      >
        <label htmlFor={input + '-kind'}>Evidence to inspect</label>
        <select
          id={input + '-kind'}
          value={kind}
          disabled={state.busy}
          onChange={(event) => {
            setKind(event.target.value as typeof kind)
            controller.clearInspection()
          }}
        >
          <option value="record">Confirmed archive</option>
          <option value="request">Original recorded request</option>
        </select>
        <label htmlFor={input}>Original archive reference</label>
        <input
          id={input}
          value={identifier}
          autoComplete="off"
          spellCheck={false}
          disabled={state.busy}
          onChange={(event) => {
            setIdentifier(event.target.value)
            controller.clearInspection()
          }}
        />
        <button
          type="submit"
          className="button button-secondary"
          disabled={state.busy || !/^[0-9a-f]{32}$/.test(identifier)}
        >
          Read exact evidence
        </button>
      </form>
      {inspected && (
        <div className="operations-evidence">
          <h4>{outcome ? 'Archive confirmed saved' : 'Recorded request; outcome unknown'}</h4>
          <p>
            Reference <code>{inspected.id}</code> ·{' '}
            {'proposal' in inspected ? inspected.proposal.records.length : inspected.records.length}{' '}
            selected notices.
          </p>
          {outcome ? (
            <p>
              Archived {new Date(outcome.result!.changed_at).toLocaleString()}. Read current counts
              separately.
            </p>
          ) : (
            <p className="inspection-warning">
              A recorded request does not prove commit or noncommit, restore consent or authorize a
              resend.
            </p>
          )}
          <button
            type="button"
            className="button button-secondary"
            disabled={state.busy || !!(state.action && state.action.id !== inspected.id)}
            onClick={() => controller.restore(inspected)}
          >
            Restore reference for status checks
          </button>
          <p className="check-meta">
            Restoration sends nothing. An unknown current reference cannot be replaced and a known
            applied result cannot regress.
          </p>
        </div>
      )}
    </section>
  )
}
