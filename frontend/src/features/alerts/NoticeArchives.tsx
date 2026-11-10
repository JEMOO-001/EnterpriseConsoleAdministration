import { useEffect, useId, useState, useSyncExternalStore } from 'react'
import { NoticeArchivesController } from './notice-archives-controller'
import { NoticeArchivePreview } from './NoticeArchivePreview'
import { noticeLabel } from './labels'
import { NoticeArchiveRecovery } from './NoticeArchiveRecovery'
import type { NoticeFamily } from '../../api/notice-archive-contract'

export function NoticeArchives({ context }: { context: string }) {
  const [controller] = useState(() => new NoticeArchivesController(context)),
    input = useId()
  useEffect(() => {
    controller.activate()
    return () => controller.dispose()
  }, [controller])
  const state = useSyncExternalStore(controller.subscribe, controller.snapshot)
  const locked = state.busy || state.uncertain || !!state.action
  return (
    <section className="operations-record" aria-labelledby={input + '-heading'}>
      <h2 id={input + '-heading'}>Archive private notices</h2>
      <p>
        Move selected saved job or certificate notices out of the recent list, keeping their
        original evidence, private references and dedupe. This does not settle health alerts,
        establish cause, delete data, recall messages or create a backup.
      </p>
      <label htmlFor={input}>Notice type</label>
      <select
        id={input}
        value={state.family}
        disabled={locked}
        onChange={(event) => controller.chooseFamily(event.target.value as NoticeFamily)}
      >
        <option value="job">Failed job notices</option>
        <option value="certificate">Certificate expiry notices</option>
      </select>
      <div className="detail-actions">
        <button
          type="button"
          className="button button-secondary"
          disabled={state.busy}
          onClick={() => void controller.loadState()}
        >
          Load current archive counts
        </button>
        <button
          type="button"
          className="button button-secondary"
          disabled={state.busy}
          onClick={() => void controller.candidates('recent')}
        >
          Load recent notices
        </button>
        <button
          type="button"
          className="button button-secondary"
          disabled={state.busy}
          onClick={() => void controller.candidates('archived')}
        >
          Read archived notices
        </button>
      </div>
      {state.busy && <p role="status">Reading or saving your local archive evidence…</p>}
      {state.error && (
        <p role="alert" className="error-notice">
          {state.error}
        </p>
      )}
      {state.status && (
        <p>
          Recent {state.status.recent_count}/100 · Archived {state.status.archived_count}/1000 ·
          Lifetime saved {state.status.notice_count} · Read{' '}
          {new Date(state.status.checked_at).toLocaleString()}.
        </p>
      )}
      {state.page && (
        <div className="operations-evidence">
          <h3>
            {state.page.view === 'recent' ? 'Choose recent notices' : 'Archived saved evidence'}
          </h3>
          {state.page.limited && (
            <p className="inspection-warning">
              Some saved evidence could not be verified. Unshown evidence remains unknown.
            </p>
          )}
          {state.page.records.length ? (
            <ul className="reference-list">
              {state.page.records.map((record) => (
                <li key={record.id}>
                  {state.page!.view === 'recent' ? (
                    <label>
                      <input
                        type="checkbox"
                        checked={state.selected.some((row) => row.id === record.id)}
                        disabled={
                          locked ||
                          (!state.selected.some((row) => row.id === record.id) &&
                            state.selected.length >= 20)
                        }
                        onChange={() => controller.toggle(record)}
                      />
                      {noticeLabel(record)}
                    </label>
                  ) : (
                    <strong>{noticeLabel(record)}</strong>
                  )}
                  <code>{record.id}</code>
                  <span>
                    Saved {new Date(record.result!.evaluated_at).toLocaleString()} ·
                    {record.result!.suppressed
                      ? 'In-app entry suppressed'
                      : 'In-app entry recorded'}
                  </span>
                </li>
              ))}
            </ul>
          ) : (
            <p>No verified notice is shown on this page. Empty limited pages may continue.</p>
          )}
          <div className="detail-actions">
            {state.page.start > 0 && (
              <button
                type="button"
                className="button button-secondary"
                disabled={state.busy}
                onClick={() => void controller.candidates(state.page!.view, state.page!.start - 20)}
              >
                Previous notices
              </button>
            )}
            {state.page.next_start !== -1 && (
              <button
                type="button"
                className="button button-secondary"
                disabled={state.busy}
                onClick={() => void controller.candidates(state.page!.view, state.page!.next_start)}
              >
                Older notices
              </button>
            )}
          </div>
        </div>
      )}
      {state.selected.length > 0 && (
        <div className="operations-evidence">
          <h3>Selected notices: {state.selected.length}/20</h3>
          <ul className="reference-list">
            {state.selected.map((record) => (
              <li key={record.id}>
                <span>{noticeLabel(record)}</span>
                <code>{record.id}</code>
                <button
                  type="button"
                  className="text-button"
                  disabled={locked}
                  onClick={() => controller.drop(record.id)}
                >
                  Remove from selection
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
      <button
        type="button"
        className="button button-secondary"
        disabled={
          locked ||
          !state.status ||
          !state.selected.length ||
          state.status.archived_count + state.selected.length > 1000
        }
        onClick={() => void controller.preview()}
      >
        Preview selected notice archive
      </button>
      {state.action && (
        <NoticeArchivePreview
          key={state.action.id + ':' + state.action.state}
          preview={state.action}
          controller={controller}
          busy={state.busy}
          uncertain={state.uncertain}
        />
      )}
      <p className="check-meta">
        100 recent plus 1,000 archived notices per account and type. Global storage remains 10,000
        original notices per type, including archived entries. Archiving may free recent account
        space while global storage remains full. Lifetime revisions do not reset. Reload notice
        policies before a new save.
      </p>
      <NoticeArchiveRecovery controller={controller} state={state} />
    </section>
  )
}
