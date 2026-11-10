import type { DataValidationStatus } from '../../api/data-validation.ts'

const progress: Record<DataValidationStatus['progress'], string> = {
  awaiting_apply: 'Preview ready. Validation has not been requested.',
  preview_expired: 'Preview expired. Validation was not requested from it.',
  claim_pending: 'Checking current permissions before sending.',
  claim_unresolved:
    'The Console stopped before recording a request intent. No intent is recorded; the outcome is not established.',
  no_intent_recorded: 'No request intent was recorded, so this Console did not send the request.',
  observing: 'Request intent recorded. No outcome has been saved yet.',
  outcome_not_established:
    'Request intent was recorded but no outcome was saved. The Server may have run, or may still be running, the validation.',
  settled: 'Saved outcome.',
}

const unknown: Record<string, string> = {
  timeout: 'The Console wait timed out. The Server may still be working.',
  connection: 'The connection failed after the request may have started.',
  http_response:
    'The Server answered with an unexpected HTTP response, which the Console does not follow.',
  invalid_response: 'The Server response was not usable evidence.',
  response_limit: 'The Server response exceeded the Console size limit.',
  cancelled:
    'The Console request was cancelled after it may have started. The Server may still be working.',
  response_withheld:
    'The response was withheld because your session or permission ended while it was in flight.',
  console_failure: 'The Console could not record this response safely.',
  clock_changed:
    'The Console clock moved backwards around the response, so no observation time or facts were saved.',
}

/** Never a success verdict: every outcome is described as what was, or was not, observed. */
export function describeOutcome(status: DataValidationStatus): string {
  switch (status.outcome) {
    case 'response_admitted':
      return 'The Server returned a response. The facts below are what it reported; they do not prove every check ran.'
    case 'native_error':
      return `The Server reported error ${status.native_code ?? 'without a code'}. This does not show which checks ran.`
    case 'refused': {
      // An in-body ArcGIS code and the HTTP status are distinct facts; both are fixed integers.
      const codes = [
        status.native_code === null ? null : `ArcGIS ${status.native_code}`,
        status.http_status === null ? null : `HTTP ${status.http_status}`,
      ].filter((code) => code !== null)
      return `The Server refused the request${codes.length ? ` (${codes.join(', ')})` : ''}. This does not prove no work ran.`
    }
    case 'fence_refused':
      // Not passing includes an interruption before the fence ran, not only a failed check.
      return "The Console's final pre-send check did not pass (it was refused or interrupted), so the Console did not open the request."
    case 'unknown':
      return `Outcome unknown. ${unknown[status.unknown_reason ?? ''] ?? ''}`.trim()
    default:
      return 'No outcome is recorded.'
  }
}

/** The labels recorded with the action; never reinterpreted through current configuration. */
export function recordedTarget(record: {
  source: string
  selector: string | null
  source_label: string | null
  selector_label: string | null
}): string {
  const server = record.source_label ?? `Label not recorded (Server alias ${record.source})`
  if (record.selector === null) return server
  const selector = record.selector_label ?? `Label not recorded (selector alias ${record.selector})`
  return `${selector} · ${server}`
}

export function describeProgress(status: DataValidationStatus): string {
  return progress[status.progress]
}

export function factValue(value: string | null): string | null {
  if (value === null) return null
  if (value === 'not_reported') return 'Not reported'
  if (value === 'unrecognized') return 'Unrecognized value'
  if (value === 'acknowledged') return 'Reported success'
  return value
}
