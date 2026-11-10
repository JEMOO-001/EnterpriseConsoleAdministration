import { useEffect, useId } from 'react'
import { Link } from 'react-router-dom'
import { useConsoleSession } from '../auth/session-context'
import { LogDebugPreview } from './LogDebugPreview'
import { LogDebugStatus } from './LogDebugStatus'
import { useLogDebug } from './useLogDebug'

interface Props {
  source: string
  actionId: string
  readOnly?: boolean
  blocked: boolean
  onAction: (id: string) => void
  onBusy: (busy: boolean) => void
}

const progress = {
  preview: 'Verifying permissions and reading a preview…',
  apply: 'Applying once, then checking the source…',
  status: 'Reading saved status…',
  recheck: 'Verifying permissions and rechecking the source…',
}

function Workflow({ context, ...props }: Props & { context: string }) {
  const heading = useId()
  const { onBusy } = props
  const readOnly = props.readOnly ?? false
  const { snapshot: workflow, actions } = useLogDebug(
    context,
    props.source,
    props.actionId,
    props.onAction,
    readOnly,
  )
  useEffect(() => {
    onBusy(Boolean(workflow.busy))
    return () => onBusy(false)
  }, [workflow.busy, onBusy])
  const disabled = props.blocked || Boolean(workflow.busy)
  const state = workflow.status?.data.state
  const unresolved = state && !['preview', 'restored', 'not_applied'].includes(state)
  const mustKeepAction = unresolved || Boolean(workflow.actionId && !workflow.preview && !state)
  const canRecheck =
    state && ['needs_recheck', 'active', 'conflict', 'restore_recheck'].includes(state)
  const awaitingRetry = Boolean(
    workflow.status?.data.next_check_at &&
    workflow.status.data.restoration_attempt === 'not_started',
  )
  const link = new URLSearchParams({
    loggingAction: workflow.actionId,
    loggingSource: props.source,
  })
  return (
    <section className="log-debug-panel" aria-labelledby={heading}>
      <h4 id={heading}>
        {readOnly ? 'Saved temporary logging action' : 'Temporary detailed logging'}
      </h4>
      {readOnly ? (
        <p className="monitoring-intro">
          This recorded source alias is absent from your current granted sources. Only saved status
          can be read here; preview, apply and native recheck are unavailable. The recorded alias
          does not establish a current physical target.
        </p>
      ) : (
        <p className="monitoring-intro">
          Preview a 15-minute FINE logging window for the selected source. The Console checks your
          current authority and a separate recovery account before allowing a change. This feature
          must be explicitly enabled by the Console administrator.
        </p>
      )}
      <div className="log-debug-actions">
        {!readOnly ? (
          <button
            type="button"
            className="button button-secondary"
            disabled={disabled || Boolean(mustKeepAction)}
            onClick={() => void actions.preview()}
          >
            Preview logging change
          </button>
        ) : null}
        {workflow.actionId ? (
          <button
            type="button"
            className="button button-secondary"
            disabled={disabled}
            onClick={() => void actions.refresh()}
          >
            Read saved status
          </button>
        ) : null}
        {!readOnly && canRecheck ? (
          <button
            type="button"
            className="button button-secondary"
            disabled={disabled || awaitingRetry}
            onClick={() => void actions.recheck()}
          >
            Recheck source now
          </button>
        ) : null}
        {workflow.actionId ? (
          <button
            type="button"
            className="button button-secondary"
            disabled={disabled}
            onClick={() => props.onAction('')}
          >
            Close saved view
          </button>
        ) : null}
      </div>
      {awaitingRetry ? (
        <p className="monitoring-filter-help">
          A recovery check is scheduled. Use Read saved status to follow its progress.
        </p>
      ) : null}
      {workflow.actionId ? (
        <p className="monitoring-filter-help">
          Closing this view leaves the recorded action and recovery requirements unchanged.
        </p>
      ) : null}
      {workflow.busy ? (
        <p className="request-loading" role="status">
          {progress[workflow.busy]}
        </p>
      ) : null}
      {workflow.error ? (
        <div className="error-notice" role="alert">
          <div>
            <strong>Request not confirmed</strong>
            <p>{workflow.error.message}</p>
            {workflow.actionId ? (
              <p>
                Read saved status before taking another action. An interrupted edit may already have
                reached the source; do not repeat it.
              </p>
            ) : (
              <p>
                A preview only reads settings. Check the Console's enablement and the required
                permissions before previewing again.
              </p>
            )}
          </div>
        </div>
      ) : null}
      {!readOnly && workflow.preview ? (
        <LogDebugPreview
          key={workflow.preview.data.id}
          result={workflow.preview}
          disabled={disabled}
          attempted={workflow.applyAttempted}
          onApply={actions.apply}
        />
      ) : null}
      {workflow.status && workflow.statusKind ? (
        <LogDebugStatus result={workflow.status} kind={workflow.statusKind} />
      ) : null}
      {workflow.actionId && (workflow.preview || workflow.status || workflow.applyAttempted) ? (
        <p>
          <Link to={`/logs?${link}`}>Reopen this saved logging action</Link>
        </p>
      ) : null}
    </section>
  )
}

export function LogDebugPanel(props: Props) {
  const session = useConsoleSession()
  const context = session.status?.context_id
  if (!props.source) return null
  if (
    !context ||
    !session.canRead ||
    session.pending ||
    session.changing ||
    session.status?.state !== 'authenticated'
  )
    return <p className="monitoring-filter-help">Sign in to inspect temporary logging.</p>
  return (
    <Workflow
      key={`${context}:${props.source}:${Boolean(props.readOnly)}`}
      context={context}
      {...props}
    />
  )
}
