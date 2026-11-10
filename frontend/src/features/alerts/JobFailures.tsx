import { useEffect, useState, useSyncExternalStore } from 'react'
import { Link } from 'react-router-dom'
import { jobKindNames } from '../../api/job-failures'
import type { JobFailure } from '../../api/job-failures'
import { JobFailuresController } from './job-failures-controller'

export function JobFailures({
  context,
  onChoose,
  selectionDisabled = false,
}: {
  context: string
  onChoose?: (job: JobFailure) => void
  selectionDisabled?: boolean
}) {
  const [controller] = useState(() => new JobFailuresController(context))
  const state = useSyncExternalStore(controller.subscribe, controller.snapshot)
  useEffect(() => {
    controller.activate()
    return () => controller.dispose()
  }, [controller])
  return (
    <section className="operations-record" aria-labelledby="job-failures-heading">
      <h2 id="job-failures-heading">Saved job failures</h2>
      <p>
        Review failures recorded by your collection jobs. A failed job does not establish component
        health, a shared cause or whether a native change occurred. Cancelled, interrupted and
        successful jobs are separate outcomes.
      </p>
      <p>
        Each explicit page examines up to 20 of your retained failed jobs. Source retention and new
        jobs can change page positions. Reviewing this list sends no notification or retry.
        {onChoose
          ? ' Select one job to preview a separate private notice below.'
          : ' Notification controls are managed separately.'}
      </p>
      <button
        type="button"
        className="button button-secondary"
        disabled={state.busy}
        onClick={() => void controller.page(0)}
      >
        Load saved failures
      </button>
      {state.busy && <p role="status">Reading your saved failed jobs…</p>}
      {state.error && (
        <p className="error-notice" role="alert">
          {state.error}
        </p>
      )}
      {state.page && (
        <>
          <p className="check-meta">
            Historical records read at {new Date(state.page.checked_at).toLocaleString()}.
          </p>
          {state.page.limited && (
            <p className="inspection-warning">
              Some job or trace evidence could not be verified, or the bounded inspection limit was
              reached. Missing evidence remains unknown.
            </p>
          )}
          {state.page.at_limit && (
            <p className="inspection-warning">
              This review stops after 10,020 retained failed-job positions. More history may exist.
            </p>
          )}
          {state.page.records.length ? (
            <ul className="reference-list">
              {state.page.records.map((record) => (
                <li key={record.id}>
                  <strong>Recorded job failure · {jobKindNames[record.kind]}</strong>
                  <p>
                    Attempt {record.attempt} · Finished{' '}
                    {new Date(record.finished_at).toLocaleString()}
                  </p>
                  <code>{record.id}</code>
                  {onChoose && (
                    <button
                      type="button"
                      className="button button-secondary"
                      disabled={selectionDisabled}
                      onClick={() => onChoose(record)}
                    >
                      Choose for a private notice
                    </button>
                  )}
                  {record.trace_evidence === 'matched_failed' && record.trace_id ? (
                    <p>
                      <Link to={`/traces/${record.trace_id}`}>Inspect matched failed trace</Link>
                    </p>
                  ) : (
                    <p>
                      {record.trace_evidence === 'missing'
                        ? 'A matching owned trace is unavailable. Trace outcome remains unknown here.'
                        : 'The saved trace does not match this job outcome. Corroborating trace evidence remains unknown.'}
                    </p>
                  )}
                </li>
              ))}
            </ul>
          ) : (
            <p>
              No verified failed job is shown on this page. This is not a healthy-system verdict.
            </p>
          )}
          <div className="detail-actions">
            {state.page.start > 0 && (
              <button
                type="button"
                className="button button-secondary"
                disabled={state.busy}
                onClick={() => void controller.page(state.page!.start - 20)}
              >
                Previous failure page
              </button>
            )}
            {state.page.next_start !== -1 && (
              <button
                type="button"
                className="button button-secondary"
                disabled={state.busy}
                onClick={() => void controller.page(state.page!.next_start)}
              >
                Older failure page
              </button>
            )}
          </div>
        </>
      )}
      <p>
        <Link to="/jobs">Review collector jobs</Link> for separate collection and retry controls.
      </p>
    </section>
  )
}
