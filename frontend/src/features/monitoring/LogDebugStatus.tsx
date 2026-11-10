import { Link } from 'react-router-dom'
import type { LogDebugResponse, LogDebugStatus as Status } from '../../api/log-debug'
import { operationTime } from '../operations/format'

const states: Record<Status['state'], string> = {
  preview: 'Preview only',
  reserved: 'Reserved; edit not started',
  dispatching: 'Request in progress or interrupted',
  needs_recheck: 'Needs a source check',
  active: 'FINE observed',
  conflict: 'Settings differ from the expected change',
  restored: 'Previous settings confirmed',
  restoring: 'Restore request in progress or interrupted',
  restore_recheck: 'Restore needs a source check',
  not_applied: 'Expired before an edit was started',
}
const attempts: Record<Status['original_attempt'], string> = {
  not_started: 'Not started',
  unrecorded: 'In progress or interrupted; completion unrecorded',
  reported: 'Response reported; observed settings are separate evidence',
  refused: 'Refusal recorded',
  unknown: 'Outcome unknown; do not repeat the edit',
}
const evidence: Record<NonNullable<Status['evidence_code']>, string> = {
  baseline_confirmed: 'Previous settings confirmed',
  baseline_unsettled: 'Previous settings observed; request completion remains unknown',
  fine_confirmed: 'FINE and preserved settings observed',
  source_conflict: 'The source identity differs from the saved action',
  level_conflict: 'The logging level differs from the expected settings',
  settings_conflict: 'Directory, retention or error-report settings differ',
}
const recoveryBlocks: Record<NonNullable<Status['recovery_block_reason']>, string> = {
  attempt_limit: 'Automatic check limit reached',
  configuration_rejected: 'Recovery configuration unavailable',
  authority_unverified: 'Recovery authority not verified',
  invalid_settings: 'Complete native settings unavailable',
}

export function LogDebugStatus({
  result,
  kind,
}: {
  result: LogDebugResponse<Status>
  kind: 'saved' | 'fresh'
}) {
  const { data, traceId } = result
  return (
    <div className="log-debug-status" aria-live="polite">
      <h5>{states[data.state]}</h5>
      <p className="monitoring-meta">
        {kind === 'fresh'
          ? 'Includes an explicit source check'
          : 'Saved status; no source contacted'}
        {' · '}Updated {operationTime(data.updated_at)}
      </p>
      {data.manual_required ? (
        <p className="log-debug-attention" role="status">
          Needs attention. Recovery is not confirmed. Review the recorded evidence and source
          settings; an uncertain edit must not be repeated.
        </p>
      ) : null}
      <dl className="operations-facts">
        <div>
          <dt>Evidence</dt>
          <dd>{data.evidence_code ? evidence[data.evidence_code] : 'No source check recorded'}</dd>
        </div>
        <div>
          <dt>{kind === 'fresh' ? 'Level in this check' : 'Last recorded level'}</dt>
          <dd>{data.current_level ?? 'Unknown'}</dd>
        </div>
        <div>
          <dt>Original level</dt>
          <dd>{data.previous_level}</dd>
        </div>
        <div>
          <dt>Original request</dt>
          <dd>{attempts[data.original_attempt]}</dd>
        </div>
        <div>
          <dt>Restore request</dt>
          <dd>{attempts[data.restoration_attempt]}</dd>
        </div>
        {data.recovery_block_reason ? (
          <div>
            <dt>Recovery needs attention</dt>
            <dd>{recoveryBlocks[data.recovery_block_reason]}</dd>
          </div>
        ) : null}
        {data.restore_due_at ? (
          <div>
            <dt>Recovery deadline</dt>
            <dd>
              {operationTime(data.restore_due_at)}
              {data.overdue ? ' · Overdue' : ''}
            </dd>
          </div>
        ) : null}
        {data.evidence_at ? (
          <div>
            <dt>Evidence recorded</dt>
            <dd>{operationTime(data.evidence_at)}</dd>
          </div>
        ) : null}
        {data.next_check_at ? (
          <div>
            <dt>Scheduled recovery check</dt>
            <dd>{operationTime(data.next_check_at)}</dd>
          </div>
        ) : null}
      </dl>
      <p className="monitoring-filter-help">
        A reported response or an observed level does not settle an unknown request. Saved status
        does not refresh native evidence or extend the signed-in session.
      </p>
      {traceId ? <Link to={`/traces/${traceId}`}>Open this action trace</Link> : null}
    </div>
  )
}
