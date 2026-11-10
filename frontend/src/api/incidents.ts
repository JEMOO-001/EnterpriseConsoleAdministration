import { readPrivateAlert, changePrivateAlert } from './alerts.ts'
import { id, integer, refused } from './alert-contract-values.ts'
import {
  incidentDetail,
  incidentOpenings,
  incidentPreview,
  incidentRecord,
  incidentsPage,
  normalizeChoice,
  previewMatchesChoice,
} from './incident-contract.ts'
import type { IncidentChoice } from './incident-contract.ts'
export type * from './incident-contract.ts'

const fallback =
  'The private incident request could not finish. Inspect its receipt or exact record before another change.'
function page(start: number, maximum: number) {
  integer(start, 0, maximum)
  if (start % 20) throw refused()
  return start
}
export const incidentsApi = {
  list: async (start: number, signal: AbortSignal) =>
    incidentsPage(
      await readPrivateAlert('/api/incidents?start=' + page(start, 100), signal, fallback),
      start,
    ),
  openings: async (start: number, signal: AbortSignal) =>
    incidentOpenings(
      await readPrivateAlert(
        '/api/incidents/openings?start=' + page(start, 2200),
        signal,
        fallback,
      ),
      start,
    ),
  detail: async (identifier: string, start: number, signal: AbortSignal) =>
    incidentDetail(
      await readPrivateAlert(
        '/api/incidents/' + id(identifier) + '?start=' + page(start, 100),
        signal,
        fallback,
      ),
      identifier,
      start,
    ),
  preview: async (context: string, choice: IncidentChoice, signal: AbortSignal) => {
    const body = normalizeChoice(choice)
    const preview = incidentPreview(
      await changePrivateAlert(context, '/api/incidents/preview', body, signal, fallback),
    )
    if (!previewMatchesChoice(preview, body)) throw refused()
    return preview
  },
  apply: async (context: string, preview: string, signal: AbortSignal) =>
    incidentRecord(
      await changePrivateAlert(
        context,
        '/api/incidents/apply',
        { preview_id: id(preview), confirm: true },
        signal,
        fallback,
      ),
    ),
  receipt: async (identifier: string, signal: AbortSignal) =>
    incidentPreview(
      await readPrivateAlert('/api/incidents/previews/' + id(identifier), signal, fallback),
    ),
  record: async (identifier: string, signal: AbortSignal) =>
    incidentRecord(
      await readPrivateAlert('/api/incidents/records/' + id(identifier), signal, fallback),
    ),
}
