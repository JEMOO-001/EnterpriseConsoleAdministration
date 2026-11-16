import { readRecordedAlert } from './alert-records.ts'
import { id, integer, object, time, instant, refused, ONE_DAY_US } from './alert-contract-values.ts'

export type CertificateBand = 'normal' | 'warning' | 'critical' | 'unknown'
export interface CertificateEvidence {
  target: string
  observed_at: string | null
  valid_from: string | null
  valid_until: string | null
  band: CertificateBand
}
export interface CertificatePage {
  job_id: string
  snapshot_id: string | null
  collected_at: string | null
  verified_snapshot: boolean
  records: CertificateEvidence[]
  start: number
  next_start: number
  examined: number
  limited: boolean
  checked_at: string
}
export function parseCertificateEvidence(value: unknown): CertificateEvidence {
  const row = object(value)
  if (typeof row.target !== 'string' || !/^[a-z][a-z0-9_-]{0,47}$/.test(row.target)) throw refused()
  const observed = row.observed_at === null ? null : time(row.observed_at)
  if (!['normal', 'warning', 'critical', 'unknown'].includes(String(row.band))) throw refused()
  if (row.band === 'unknown') {
    if (row.valid_from !== null || row.valid_until !== null) throw refused()
    return {
      target: row.target,
      observed_at: observed,
      valid_from: null,
      valid_until: null,
      band: 'unknown',
    }
  }
  const start = time(row.valid_from),
    end = time(row.valid_until)
  if (observed === null || instant(start) > instant(observed) || instant(end) <= instant(observed))
    throw refused()
  const remaining = instant(end) - instant(observed)
  const band =
    remaining < 7n * ONE_DAY_US ? 'critical' : remaining < 30n * ONE_DAY_US ? 'warning' : 'normal'
  if (row.band !== band) throw refused()
  return { target: row.target, observed_at: observed, valid_from: start, valid_until: end, band }
}
export function certificatePage(
  value: unknown,
  identifier: string,
  start: number,
): CertificatePage {
  const row = object(value)
  if (
    id(row.job_id) !== identifier ||
    integer(row.start, 0, 280) !== start ||
    start % 20 ||
    typeof row.verified_snapshot !== 'boolean' ||
    typeof row.limited !== 'boolean' ||
    !Array.isArray(row.records) ||
    row.records.length > 20
  )
    throw refused()
  const snapshot = row.snapshot_id === null ? null : id(row.snapshot_id)
  const collected = row.collected_at === null ? null : time(row.collected_at)
  const checked = time(row.checked_at),
    examined = integer(row.examined, 0, 20)
  const next = row.next_start === -1 ? -1 : integer(row.next_start, 0, 280)
  const records = row.records.map(parseCertificateEvidence)
  if (
    (next !== -1 && (next !== start + 20 || examined !== 20)) ||
    records.length > examined ||
    new Set(records.map((item) => item.target)).size !== records.length ||
    (records.some((item) => item.band === 'unknown') && !row.limited)
  )
    throw refused()
  if (row.verified_snapshot) {
    if (
      snapshot === null ||
      collected === null ||
      instant(collected) > instant(checked) ||
      records.some(
        (item) =>
          item.observed_at !== null &&
          (instant(item.observed_at) < instant(collected) ||
            instant(item.observed_at) > instant(checked)),
      )
    )
      throw refused()
  } else if (
    snapshot !== null ||
    collected !== null ||
    records.length ||
    examined ||
    next !== -1 ||
    !row.limited
  )
    throw refused()
  return {
    job_id: identifier,
    snapshot_id: snapshot,
    collected_at: collected,
    verified_snapshot: row.verified_snapshot,
    records,
    start,
    next_start: next,
    examined,
    limited: row.limited,
    checked_at: checked,
  }
}
export const certificateEvidenceApi = {
  read: async (context: string, identifier: string, start: number, signal: AbortSignal) => {
    id(identifier)
    integer(start, 0, 280)
    if (start % 20) throw refused()
    return certificatePage(
      await readRecordedAlert(
        context,
        '/api/alerts/certificate-evidence/' + identifier + '?start=' + start,
        signal,
        'Saved certificate evidence is unavailable. Current certificate state remains unknown.',
      ),
      identifier,
      start,
    )
  },
}
