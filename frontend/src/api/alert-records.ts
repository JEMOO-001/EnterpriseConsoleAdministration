import { authApi } from './auth.ts'
import { ConsoleReadError, safeConsoleFailure } from './session-read.ts'
import {
  REQUEST_START_MAX,
  evaluationRequest,
  evaluationRequestPage,
} from './evaluation-requests.ts'
import { readPrivateAlert } from './alerts.ts'
import type { Preview } from './alerts.ts'
import { alertPreview } from './alert-evaluation-contract.ts'
import { object, id, integer, time, refused } from './alert-contract-values.ts'

export interface SavedOutcome {
  preview: Preview
  checked_at: string
}
export interface SavedOutcomePage {
  records: Preview[]
  start: number
  next_start: number
  limited: boolean
  checked_at: string
}
export const OUTCOME_START_MAX = 111000

function applied(value: unknown): Preview {
  const preview = alertPreview(value)
  if (preview.state !== 'applied' || preview.result === null) throw refused()
  return preview
}
export function parseSavedOutcome(value: unknown, identifier: string): SavedOutcome {
  const row = object(value),
    preview = applied(row.preview)
  if (preview.id !== identifier) throw refused()
  return { preview, checked_at: time(row.checked_at) }
}
export function parseSavedOutcomePage(value: unknown, start: number): SavedOutcomePage {
  const row = object(value)
  if (!Array.isArray(row.records) || row.records.length > 20 || typeof row.limited !== 'boolean')
    throw refused()
  const records = row.records.map(applied)
  const actual = integer(row.start, 0, OUTCOME_START_MAX)
  const next = row.next_start === -1 ? -1 : integer(row.next_start, 0, OUTCOME_START_MAX)
  if (
    actual !== start ||
    actual % 20 ||
    (next !== -1 && next !== start + 20) ||
    new Set(records.map((record) => record.id)).size !== records.length
  )
    throw refused()
  return {
    records,
    start: actual,
    next_start: next,
    limited: row.limited,
    checked_at: time(row.checked_at),
  }
}
class RecordedAccountChanged extends Error {
  constructor() {
    super('The signed-in account changed. Read recorded outcomes again.')
  }
}
async function ownedRead(context: string, path: string, signal: AbortSignal) {
  const verify = async () => {
    signal.throwIfAborted()
    const session = await authApi.session(signal)
    signal.throwIfAborted()
    if (session.state !== 'authenticated' || session.context_id !== context)
      throw new RecordedAccountChanged()
  }
  await verify()
  const value = await readPrivateAlert<unknown>(
    path,
    signal,
    'The saved outcome is unavailable. Keep earlier outcomes unknown until exact saved evidence can be read.',
  )
  await verify()
  return value
}
export async function readRecordedAlert(
  context: string,
  path: string,
  signal: AbortSignal,
  fallback = 'The recorded evaluation request is unavailable. Keep unverified outcomes unknown; no evaluation was resent.',
) {
  try {
    return await ownedRead(context, path, signal)
  } catch (error) {
    signal.throwIfAborted()
    if (error instanceof ConsoleReadError) throw safeConsoleFailure(error, fallback)
    if (error instanceof RecordedAccountChanged) throw new RecordedAccountChanged()
    throw new Error(fallback)
  }
}
export const alertRecordsApi = {
  requests: async (context: string, start: number, signal: AbortSignal) => {
    integer(start, 0, REQUEST_START_MAX)
    if (start % 20) throw refused()
    return evaluationRequestPage(
      await readRecordedAlert(context, '/api/alerts/requests?start=' + start, signal),
      start,
    )
  },
  request: async (context: string, identifier: string, signal: AbortSignal) => {
    id(identifier)
    const record = evaluationRequest(
      await readRecordedAlert(context, '/api/alerts/requests/' + identifier, signal),
    )
    if (record.id !== identifier) throw refused()
    return record
  },
  record: async (context: string, identifier: string, signal: AbortSignal) => {
    id(identifier)
    return parseSavedOutcome(
      await ownedRead(context, '/api/alerts/records/' + identifier, signal),
      identifier,
    )
  },
  page: async (context: string, start: number, signal: AbortSignal) => {
    integer(start, 0, OUTCOME_START_MAX)
    if (start % 20) throw refused()
    return parseSavedOutcomePage(
      await ownedRead(context, '/api/alerts/records?start=' + start, signal),
      start,
    )
  },
}
