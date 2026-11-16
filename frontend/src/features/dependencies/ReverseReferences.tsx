import { RequestState } from '../../components/RequestState'
import { ReverseIndexProgress } from './ReverseIndexProgress'
import { ReverseMatchList } from './ReverseMatchList'
import { ReverseUrlReferences } from './ReverseUrlReferences'
import { useReverseIndex } from './useReverseIndex'

/** "Where is this item used?" from the operator's private index, re-read now on explicit request. */
export function ReverseReferences({
  itemId,
  canRefreshItem = false,
}: {
  itemId: string
  canRefreshItem?: boolean
}) {
  const { signedIn, scopeKey, snapshot, canChange, actions } = useReverseIndex(itemId)
  const { status, busy } = snapshot
  // Defensive: the controller only keeps a report bound to the current run and revision.
  const report =
    snapshot.report && status?.run && snapshot.report.run_id === status.run.run_id
      ? snapshot.report
      : null
  return (
    <section className="settings-section" aria-labelledby="reverse-references-heading">
      <h2 id="reverse-references-heading">Where is this item used?</h2>
      <p className="muted">
        Finds apps and maps that reference this item by its item ID, using your private saved index
        and re-reading each candidate now. Use the separate address check below for URL references.
      </p>
      {!signedIn ? (
        <p>Sign in to build your private index and look up where this item is used.</p>
      ) : (
        <>
          {busy === 'status' ? (
            <p className="request-loading" role="status">
              Reading your saved index status…
            </p>
          ) : snapshot.statusError ? (
            <div className="error-notice" role="alert">
              <div>
                <strong>Saved index status unavailable</strong>
                <p>{snapshot.statusError.message}</p>
                <p>
                  {status
                    ? 'The status shown below is from the last successful read.'
                    : 'Index controls are unavailable until your saved status is read.'}{' '}
                  Reading status uses Console storage only; it does not contact Portal.
                </p>
                {!snapshot.needsStatus ? (
                  <button
                    className="button button-secondary"
                    type="button"
                    disabled={busy !== null}
                    onClick={() => void actions.load()}
                  >
                    Check status
                  </button>
                ) : null}
              </div>
            </div>
          ) : null}
          {status ? (
            <ReverseIndexProgress
              status={status}
              busy={!canChange}
              outcome={snapshot.outcome}
              onAction={(action) => void actions.act(action)}
            />
          ) : null}
          {snapshot.needsStatus ? (
            <div className="inspection-warning" role="alert">
              <strong>
                {snapshot.uncertain
                  ? 'Outcome unknown'
                  : snapshot.stale
                    ? 'Lookup withheld'
                    : 'Index change refused'}
              </strong>
              <p>
                {snapshot.uncertain
                  ? 'The response did not arrive or could not be verified. The change may have been saved; nothing is resent automatically.'
                  : (snapshot.error?.message ?? 'The index change was refused.')}
              </p>
              <p>Index controls stay locked until a fresh status read succeeds.</p>
              <button
                className="button button-secondary"
                type="button"
                disabled={busy !== null}
                onClick={() => void actions.load()}
              >
                Check status
              </button>
            </div>
          ) : null}
          <div className="detail-actions">
            <button
              className="button button-primary"
              type="button"
              disabled={!canChange || !status?.run}
              onClick={() => void actions.lookup(0)}
            >
              Find where this item is used
            </button>
            {canRefreshItem ? (
              <button
                className="button button-secondary"
                type="button"
                disabled={!canChange || !status?.run || status.run.status === 'blocked'}
                onClick={() => void actions.refresh(itemId)}
              >
                Refresh this app or map in my index
              </button>
            ) : null}
          </div>
          {busy === 'lookup' ? (
            <RequestState loading error={null} />
          ) : !snapshot.needsStatus && snapshot.error ? (
            <RequestState loading={false} error={snapshot.error} />
          ) : null}
          {report ? (
            <ReverseMatchList
              report={report}
              busy={!canChange}
              onPage={(start) => void actions.lookup(start)}
              onRefresh={(sourceId) => void actions.refresh(sourceId)}
            />
          ) : null}
          {status?.run ? (
            <ReverseUrlReferences
              key={scopeKey}
              enabled={canChange}
              loading={busy === 'url'}
              report={snapshot.urlReport}
              error={snapshot.urlError}
              onCheck={(url, start) => void actions.lookupUrl(url, start)}
              onEdit={actions.clearUrlReport}
            />
          ) : null}
          {status ? (
            <details>
              <summary>What this index covers</summary>
              <ul className="inspection-notes">
                {status.limitations.map((note, index) => (
                  <li key={`${index}-${note}`}>{note}</li>
                ))}
              </ul>
            </details>
          ) : null}
        </>
      )}
    </section>
  )
}
