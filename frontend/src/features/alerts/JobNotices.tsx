import { useEffect, useId, useState, useSyncExternalStore } from 'react'
import { JobFailures } from './JobFailures'
import { MaintenanceControls } from './MaintenanceControls'
import { JobNoticePreview } from './JobNoticePreview'
import { MaintenanceRequests } from './MaintenanceRequests'
import { JobNoticeAttempts } from './JobNoticeAttempts'
import { JobNoticesController } from './job-notices-controller'
import { jobKindNames } from '../../api/job-failures'

function RecordInspector({
  controller,
  busy,
}: {
  controller: JobNoticesController
  busy: boolean
}) {
  const formId = useId(),
    [reference, setReference] = useState(''),
    [family, setFamily] = useState<'notice' | 'maintenance'>('notice')
  return (
    <form
      onSubmit={(event) => {
        event.preventDefault()
        if (!busy && /^[0-9a-f]{32}$/.test(reference)) void controller.inspect(family, reference)
      }}
    >
      <label htmlFor={formId + '-kind'}>Saved record type</label>
      <select
        id={formId + '-kind'}
        value={family}
        disabled={busy}
        onChange={(event) => {
          setFamily(event.target.value as typeof family)
          controller.clearInspection()
        }}
      >
        <option value="notice">Job notice</option>
        <option value="maintenance">Job maintenance</option>
      </select>
      <label htmlFor={formId}>Original action reference</label>
      <input
        id={formId}
        value={reference}
        disabled={busy}
        autoComplete="off"
        spellCheck={false}
        onChange={(event) => {
          setReference(event.target.value)
          controller.clearInspection()
        }}
      />
      <button
        className="button button-secondary"
        type="submit"
        disabled={busy || !/^[0-9a-f]{32}$/.test(reference)}
      >
        Read saved record
      </button>
    </form>
  )
}

export function JobNotices({ context }: { context: string }) {
  const [controller] = useState(() => new JobNoticesController(context))
  const state = useSyncExternalStore(controller.subscribe, controller.snapshot)
  useEffect(() => {
    controller.activate()
    return () => controller.dispose()
  }, [controller])
  const locked = state.busy || state.uncertain || !!state.action
  const policy = state.policy,
    inspected = state.inspected
  return (
    <>
      <JobFailures context={context} onChoose={controller.select} selectionDisabled={locked} />
      <section className="operations-record" aria-labelledby="job-notice-heading">
        <h2 id="job-notice-heading">Private job notifications</h2>
        <p>
          Choose one saved failed collection job above. A confirmed local evaluation can add one
          private inbox entry per attempt; repeated evaluation cannot create another notice for that
          same job. Retrying a job creates a separate attempt.
        </p>
        <p>
          Up to 100 recent and 1,000 archived immutable notices per account, with 10,000 retained
          across the Console. Capacity refuses new entries and preserves saved outcomes. Evaluation
          and external delivery are not scheduled automatically.
        </p>
        {state.selected && (
          <div className="operations-evidence">
            <h3>{jobKindNames[state.selected.kind]}</h3>
            <p>
              Selected job <code>{state.selected.id}</code>
            </p>
            <button
              type="button"
              className="button button-secondary"
              disabled={state.busy}
              onClick={() => void controller.loadPolicy()}
            >
              Read current job policy
            </button>
            {policy && (
              <>
                <p>
                  Recent notices: {policy.recent_notice_count ?? policy.notice_count}/100 ·
                  Archived: {policy.archived_notice_count ?? 0}/1000 · Lifetime saved:{' '}
                  {policy.notice_count} · This kind: {policy.revision}.
                </p>
                <button
                  type="button"
                  className="button button-secondary"
                  disabled={locked || (policy.recent_notice_count ?? policy.notice_count) >= 100}
                  onClick={() => void controller.previewNotice()}
                >
                  Preview this job notice
                </button>
                <MaintenanceControls
                  key={policy.probe + ':' + policy.revision + ':' + policy.maintenance.revision}
                  probe={policy.probe}
                  state={policy.maintenance}
                  disabled={locked}
                  description="During this window only new in-app notices for this job kind are suppressed. The historical failure is still saved. Public endpoint health policies are separate; there is no deferred send."
                  controller={{
                    previewMaintenance: (_probe, choice) => controller.previewMaintenance(choice),
                  }}
                />
              </>
            )}
          </div>
        )}
        {state.busy && <p role="status">Reading or saving private job notification records…</p>}
        {state.error && (
          <p className="error-notice" role="alert">
            {state.error}
          </p>
        )}
        {state.uncertain && (
          <p className="inspection-warning">
            An earlier save remains unknown. Further saves and selection changes are locked until
            exact saved evidence resolves it.
          </p>
        )}
      </section>
      {state.action && (
        <JobNoticePreview
          key={state.action.family + state.action.preview.id}
          action={state.action}
          controller={controller}
          busy={state.busy}
          uncertain={state.uncertain}
        />
      )}
      <JobNoticeAttempts
        controller={controller}
        history={state.attempts}
        inspected={state.inspectedAttempt}
        action={state.action}
        busy={state.busy}
      />
      <MaintenanceRequests
        context={context}
        family="job_maintenance"
        onRestore={controller.restoreMaintenanceRequest}
      />
      <section className="operations-record" aria-labelledby="job-notice-records-heading">
        <h2 id="job-notice-records-heading">Saved job notice records</h2>
        <p>
          These owner-only records survive ordinary source-job and receipt cleanup and new sign-in.
          A missing or unreadable record leaves earlier outcomes unknown. Reading a record does not
          authorize or replay a save.
        </p>
        <button
          type="button"
          className="button button-secondary"
          disabled={state.busy}
          onClick={() => void controller.history(0)}
        >
          Load saved notices
        </button>
        <RecordInspector controller={controller} busy={state.busy} />
        {state.history && (
          <>
            {state.history.limited && (
              <p className="inspection-warning">
                Some saved records could not be verified. Their outcomes remain unknown.
              </p>
            )}
            {state.history.records.length ? (
              <ul className="reference-list">
                {state.history.records.map((p) => (
                  <li key={p.id}>
                    <button
                      type="button"
                      className="text-button"
                      disabled={state.busy}
                      onClick={() => void controller.inspect('notice', p.id)}
                    >
                      {jobKindNames[p.job.kind]} ·{' '}
                      {p.result?.inbox ? 'Private inbox entry' : 'Notification suppressed'} ·{' '}
                      {new Date(p.result!.evaluated_at).toLocaleString()}
                    </button>
                    <code>{p.id}</code>
                  </li>
                ))}
              </ul>
            ) : (
              <p>
                No verified notice is shown on this page. This does not prove an earlier request was
                not saved.
              </p>
            )}
            <div className="detail-actions">
              {state.history.start > 0 && (
                <button
                  type="button"
                  className="button button-secondary"
                  disabled={state.busy}
                  onClick={() => void controller.history(state.history!.start - 20)}
                >
                  Previous notices
                </button>
              )}
              {state.history.next_start !== -1 && (
                <button
                  type="button"
                  className="button button-secondary"
                  disabled={state.busy}
                  onClick={() => void controller.history(state.history!.next_start)}
                >
                  Older notices
                </button>
              )}
            </div>
          </>
        )}
        {inspected?.family === 'notice' && (
          <div className="operations-evidence">
            <h3>Confirmed saved job notice</h3>
            <p>
              Reference <code>{inspected.preview.id}</code> · Job{' '}
              <code>{inspected.preview.job.id}</code>
            </p>
            <p>
              {jobKindNames[inspected.preview.job.kind]} · Saved{' '}
              {new Date(inspected.preview.result!.evaluated_at).toLocaleString()} ·{' '}
              {inspected.preview.result!.inbox
                ? 'Private inbox entry recorded'
                : 'Notification suppressed'}
            </p>
            {inspected.preview.maintenance_window_id && (
              <p>
                Suppression window <code>{inspected.preview.maintenance_window_id}</code>
              </p>
            )}
            <p>
              Historical failure evidence does not establish current component health. Trace
              evidence: {inspected.preview.job.trace_evidence.replaceAll('_', ' ')}.
            </p>
          </div>
        )}
        {inspected?.family === 'maintenance' && (
          <div className="operations-evidence">
            <h3>Confirmed saved job maintenance</h3>
            <p>
              Reference <code>{inspected.result.id}</code> · {inspected.result.probe} ·{' '}
              {inspected.result.action}
            </p>
            <p>
              Revision {inspected.result.maintenance_revision} · {inspected.result.window.starts_at}{' '}
              to {inspected.result.window.ends_at} ·{' '}
              {inspected.result.window.reason.replaceAll('_', ' ')}
            </p>
            {inspected.result.window.cancelled_at && (
              <p>Cancelled {inspected.result.window.cancelled_at}</p>
            )}
          </div>
        )}
      </section>
    </>
  )
}
