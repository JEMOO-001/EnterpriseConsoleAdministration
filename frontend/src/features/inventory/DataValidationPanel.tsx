import { useCallback, useId, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import {
  kindLabels,
  validActionId,
  type DataValidationOptions,
  type DataValidationRequest,
  type DataValidationStatus as Status,
  type ValidationOperation,
} from '../../api/data-validation'
import { useConsoleSession } from '../auth/session-context'
import { operationTime } from '../operations/format'
import { DataValidationPreview } from './DataValidationPreview'
import { DataValidationStatus } from './DataValidationStatus'
import { describeProgress, recordedTarget } from './data-validation-labels'
import { useDataValidation } from './useDataValidation'

const progressText = {
  preview: 'Verifying permissions and the current registration…',
  apply:
    'Requesting validation once. The Console waits up to 60 seconds for the Server, 2.5 minutes in total…',
  status: 'Reading saved status…',
}

interface Target {
  key: string
  label: string
  request: DataValidationRequest
}

function targets(options: DataValidationOptions | null, operation: ValidationOperation): Target[] {
  if (!options?.enabled) return []
  if (operation === 'validate_all')
    return options.servers
      .filter((server) => server.operations.includes('validate_all'))
      .map((server) => ({
        key: server.key,
        label: server.label,
        request: { operation, source: server.key, selector: null },
      }))
  return options.machines.map((machine) => ({
    key: machine.key,
    label: `${machine.label} · ${machine.source_label} (${machine.kind_label})`,
    request: { operation, source: machine.source, selector: machine.key },
  }))
}

function Workflow({ context }: { context: string }) {
  const headingId = useId()
  const [params, setParams] = useSearchParams()
  const saved = params.getAll('dataValidation')
  const actionId = saved.length === 1 && validActionId(saved[0]) ? saved[0] : ''
  const remember = useCallback(
    (id: string) =>
      setParams((current) => {
        const next = new URLSearchParams(current)
        if (id) next.set('dataValidation', id)
        else next.delete('dataValidation')
        return next
      }),
    [setParams],
  )
  const { snapshot, actions } = useDataValidation(context, actionId, remember)
  const [chosenOperation, setOperation] = useState<ValidationOperation | null>(null)
  const [choice, setChoice] = useState('')
  const options = snapshot.options
  const permitted = (['validate_all', 'machine'] as const).filter((operation) =>
    options?.servers.some((server) => server.operations.includes(operation)),
  )
  const operation =
    chosenOperation && permitted.includes(chosenOperation) ? chosenOperation : permitted[0]
  const available = operation ? targets(options, operation) : []
  const selected = available.find((item) => item.key === choice) ?? available[0]
  const busy = Boolean(snapshot.busy) || snapshot.loading
  const status = snapshot.status?.data
  const preview = snapshot.preview?.data
  function change(next: { operation?: ValidationOperation; choice?: string }) {
    actions.retarget()
    if (next.operation) setOperation(next.operation)
    if (next.choice !== undefined) setChoice(next.choice)
  }
  return (
    <section className="data-validation" aria-labelledby={headingId}>
      <h3 id={headingId}>Request Data Store validation</h3>
      <p className="monitoring-intro">
        Ask a configured Server to validate its data registrations, or one configured Data Store
        machine. Nothing is sent until you review a preview and confirm it.
      </p>
      {saved.length > 0 && !actionId ? (
        <div className="error-notice" role="alert">
          <p>The saved validation reference is invalid.</p>
          <button type="button" className="button button-secondary" onClick={() => remember('')}>
            Close it
          </button>
        </div>
      ) : null}
      {snapshot.loading ? (
        <p className="request-loading" role="status">
          {options ? 'Refreshing validation targets…' : 'Reading configured validation targets…'}
        </p>
      ) : null}
      {snapshot.loadError ? (
        <div className="error-notice" role="alert">
          <p>{snapshot.loadError.message}</p>
          <button
            type="button"
            className="button button-secondary"
            disabled={busy}
            onClick={() => void actions.load()}
          >
            Try again
          </button>
        </div>
      ) : null}
      {options && !options.enabled ? (
        <p className="inspection-warning" role="status">
          Data Store validation is not enabled on this Console. A Console administrator must enable
          it and grant your account.
        </p>
      ) : null}
      {options?.enabled && !permitted.length ? (
        <p className="monitoring-filter-help">Your account has no Data Store validation grants.</p>
      ) : null}
      {options?.enabled && operation ? (
        <form
          className="content-filters data-validation-form"
          onSubmit={(event) => {
            event.preventDefault()
            if (selected) void actions.preview(selected.request)
          }}
        >
          <fieldset disabled={busy}>
            <legend>Validation</legend>
            <label>
              <input
                type="radio"
                name="data-validation-operation"
                checked={operation === 'validate_all'}
                disabled={!permitted.includes('validate_all')}
                onChange={() => change({ operation: 'validate_all' })}
              />
              Every data registration on a Server
            </label>
            <label>
              <input
                type="radio"
                name="data-validation-operation"
                checked={operation === 'machine'}
                disabled={!permitted.includes('machine')}
                onChange={() => change({ operation: 'machine' })}
              />
              One configured Data Store machine
            </label>
          </fieldset>
          {available.length ? (
            <label>
              {operation === 'validate_all' ? 'Server' : 'Data Store machine'}
              <select
                value={selected?.key ?? ''}
                disabled={busy}
                onChange={(event) => change({ choice: event.target.value })}
              >
                {available.map((item) => (
                  <option key={item.key} value={item.key}>
                    {item.label}
                  </option>
                ))}
              </select>
            </label>
          ) : (
            <p className="monitoring-filter-help">
              Your machine-validation grant has no configured Data Store machine selector.
            </p>
          )}
          <button type="submit" className="button button-secondary" disabled={busy || !selected}>
            Preview validation
          </button>
        </form>
      ) : null}
      {snapshot.busy ? (
        <p className="request-loading" role="status">
          {progressText[snapshot.busy]}
        </p>
      ) : null}
      {snapshot.busy === 'apply' && actionId !== snapshot.actionId ? (
        <p className="inspection-warning" role="status">
          The selected saved view opens after this request finishes. Leaving does not stop work the
          Server may already have started.
        </p>
      ) : null}
      {snapshot.error ? (
        <div className="error-notice" role="alert">
          <div>
            <strong>Request not confirmed</strong>
            <p>{snapshot.error.message}</p>
            {snapshot.applyAttempted ? (
              <p>
                Read the saved status before doing anything else. The request may already have
                reached the Server; do not repeat it.
              </p>
            ) : null}
          </div>
        </div>
      ) : null}
      {preview && snapshot.preview ? (
        <DataValidationPreview
          key={preview.id}
          result={snapshot.preview}
          target={recordedTarget(preview)}
          kindLabel={preview.kind ? kindLabels[preview.kind] : null}
          disabled={busy}
          attempted={snapshot.applyAttempted}
          onApply={actions.apply}
        />
      ) : null}
      {status ? <DataValidationStatus status={status} target={recordedTarget(status)} /> : null}
      {snapshot.actionId ? (
        <div className="data-validation-actions">
          <button
            type="button"
            className="button button-secondary"
            disabled={busy}
            onClick={() => void actions.refresh()}
          >
            Read saved status
          </button>
          <button
            type="button"
            className="button button-secondary"
            disabled={busy}
            onClick={() => remember('')}
          >
            Close saved view
          </button>
        </div>
      ) : null}
      <History
        history={snapshot.history}
        selected={snapshot.actionId}
        disabled={busy}
        onOpen={remember}
        onRefresh={() => void actions.load()}
      />
    </section>
  )
}

function History({
  history,
  selected,
  disabled,
  onOpen,
  onRefresh,
}: {
  history: readonly Status[] | null
  selected: string
  disabled: boolean
  onOpen: (id: string) => void
  onRefresh: () => void
}) {
  return (
    <details className="data-validation-history">
      <summary>Your recent validations</summary>
      {history?.length ? (
        <ul>
          {history.map((item) => (
            <li key={item.id}>
              <button
                type="button"
                className="button button-secondary"
                disabled={disabled || item.id === selected}
                onClick={() => onOpen(item.id)}
              >
                {recordedTarget(item)} · {operationTime(item.created_at)}
              </button>{' '}
              <span>{describeProgress(item)}</span>
            </li>
          ))}
        </ul>
      ) : (
        <p>{history ? 'No saved validations yet.' : 'Saved validations are not loaded.'}</p>
      )}
      <button
        type="button"
        className="button button-secondary"
        disabled={disabled}
        onClick={onRefresh}
      >
        Refresh recent validations
      </button>
    </details>
  )
}

export function DataValidationPanel() {
  const session = useConsoleSession()
  const context = session.status?.context_id
  if (
    !context ||
    !session.canRead ||
    session.pending ||
    session.changing ||
    session.status?.state !== 'authenticated'
  )
    return <p className="monitoring-filter-help">Sign in to request Data Store validation.</p>
  return <Workflow key={context} context={context} />
}
