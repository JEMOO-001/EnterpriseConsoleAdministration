import type { LoggingChangeStage } from '../../api/logging-changes'

export const loggingChangeLabels: Record<LoggingChangeStage, string> = {
  reserved: 'Change reserved; a reservation does not establish native dispatch',
  dispatching: 'Original request dispatch intent recorded; its outcome is recorded separately',
  reported: 'Original request reported success; this alone does not prove settings changed',
  refused: 'Original request was refused; inspect saved evidence',
  unknown: 'Original request outcome unknown; this view does not settle the attempt',
  restore_dispatching: 'Restoration dispatch intent recorded; its outcome is recorded separately',
  restore_reported: 'Restoration request reported success; this alone does not prove restoration',
  restore_refused: 'Restoration request was refused; inspect saved evidence',
  restore_unknown: 'Restoration outcome unknown; this view does not settle the attempt',
  restore_claimed: 'Recovery claim recorded; no native edit is established by this event',
  restore_check_failed: 'Recovery settings or authority check failed; inspect saved evidence',
  restore_manual_required: 'Recovery requires operator review',
  reservation_abandoned: 'Unused reservation released without a recorded dispatch',
  baseline_confirmed: 'Baseline settings observed; inspect saved action for request certainty',
  baseline_unsettled: 'Baseline settings observed while a request outcome remains unknown',
  fine_confirmed: 'FINE settings observed; this does not settle an unknown request outcome',
  source_conflict: 'Source evidence conflicts with the saved action',
  level_conflict: 'Observed logging level conflicts with the expected level',
  settings_conflict: 'Observed logging settings conflict with the preserved settings',
}
