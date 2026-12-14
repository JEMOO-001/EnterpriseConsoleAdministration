import { authApi } from './auth.ts'
import { changePrivateAlert } from './alerts.ts'
import { readRecordedAlert } from './alert-records.ts'
import { ConsoleReadError, safeConsoleFailure } from './session-read.ts'
import { id, integer, refused, instant } from './alert-contract-values.ts'
import {
  certPolicy,
  certPreview,
  certResult,
  certRequest,
  certPage,
  certMaintenancePreview,
  certMaintenanceResult,
  certMaintenanceRequest,
} from './certificate-notice-contract.ts'
import type {
  CertPolicy,
  CertNoticePreview,
  CertMaintenancePreview,
} from './certificate-notice-contract.ts'
import type { MaintenanceChoice } from './alert-maintenance-contract.ts'

const base = '/api/alerts/certificate-notices'
const fallback =
  'The private certificate request is unavailable. Keep uncertain outcomes unknown and inspect the exact record.'
class AccountChanged extends Error {
  constructor() {
    super('The signed-in account changed. Read certificate records again.')
  }
}
async function request(context: string, path: string, signal: AbortSignal, body?: object) {
  if (body === undefined) return await readRecordedAlert(context, path, signal, fallback)
  try {
    const verify = async () => {
      signal.throwIfAborted()
      const account = await authApi.session(signal)
      signal.throwIfAborted()
      if (account.state !== 'authenticated' || account.context_id !== context)
        throw new AccountChanged()
    }
    await verify()
    const value = await changePrivateAlert<unknown>(context, path, body, signal, fallback)
    await verify()
    return value
  } catch (error) {
    signal.throwIfAborted()
    if (error instanceof AccountChanged) throw error
    if (error instanceof ConsoleReadError) throw safeConsoleFailure(error, fallback)
    throw new Error(fallback)
  }
}
function position(start: number, max: number) {
  integer(start, 0, max)
  if (start % 20) throw refused()
}
const target = (value: string) => {
  if (!/^[a-z][a-z0-9_-]{0,47}$/.test(value)) throw refused()
  return value
}
function sameReference<T extends { id: string }>(value: T, identifier: string): T {
  if (value.id !== identifier) throw refused()
  return value
}
export const certificateNoticesApi = {
  policy: async (context: string, signal: AbortSignal) =>
    certPolicy(await request(context, base + '/policy', signal)),
  preview: async (
    context: string,
    job: string,
    key: string,
    policy: CertPolicy,
    signal: AbortSignal,
  ) =>
    certPreview(
      await request(context, base + '/preview', signal, {
        job_id: id(job),
        target: target(key),
        revision: policy.revision,
        maintenance_revision: policy.maintenance.revision,
      }),
    ),
  apply: async (context: string, identifier: string, signal: AbortSignal) =>
    sameReference(
      certResult(
        await request(context, base + '/apply', signal, {
          preview_id: id(identifier),
          confirm: true,
        }),
      ),
      identifier,
    ),
  receipt: async (context: string, identifier: string, signal: AbortSignal) =>
    sameReference(
      certPreview(await request(context, base + '/previews/' + id(identifier), signal)),
      identifier,
    ),
  record: async (context: string, identifier: string, signal: AbortSignal) => {
    const result = certPreview(await request(context, base + '/records/' + id(identifier), signal))
    if (result.id !== identifier || result.state !== 'applied') throw refused()
    return result
  },
  history: async (context: string, start: number, signal: AbortSignal) => {
    position(start, 1080)
    return certPage(
      await request(context, base + '/history?start=' + start, signal),
      start,
      1080,
      (value) => {
        const record = certPreview(value)
        if (record.state !== 'applied') throw refused()
        return record
      },
      (record) => record.result!.evaluated_at,
    )
  },
  requests: async (context: string, start: number, signal: AbortSignal) => {
    position(start, 120)
    const page = certPage(
      await request(context, base + '/requests?start=' + start, signal),
      start,
      120,
      certRequest,
      (record) => record.requested_at,
    )
    if (
      page.records.some(
        (r) =>
          (r.limited && !page.limited) ||
          (r.outcome && instant(r.outcome.evaluated_at) > instant(page.checked_at)),
      )
    )
      throw refused()
    return page
  },
  request: async (context: string, identifier: string, signal: AbortSignal) => {
    const result = certRequest(await request(context, base + '/requests/' + id(identifier), signal))
    if (result.id !== identifier) throw refused()
    return result
  },
  maintenancePreview: async (
    context: string,
    policy: CertPolicy,
    choice: MaintenanceChoice,
    signal: AbortSignal,
  ) =>
    certMaintenancePreview(
      await request(context, base + '/maintenance/preview', signal, {
        ...choice,
        probe: 'cert_expiry',
        revision: policy.revision,
        maintenance_revision: policy.maintenance.revision,
      }),
    ),
  maintenanceApply: async (context: string, identifier: string, signal: AbortSignal) =>
    sameReference(
      certMaintenanceResult(
        await request(context, base + '/maintenance/apply', signal, {
          preview_id: id(identifier),
          confirm: true,
        }),
      ),
      identifier,
    ),
  maintenanceReceipt: async (context: string, identifier: string, signal: AbortSignal) =>
    sameReference(
      certMaintenancePreview(
        await request(context, base + '/maintenance/previews/' + id(identifier), signal),
      ),
      identifier,
    ),
  maintenanceRecord: async (context: string, identifier: string, signal: AbortSignal) => {
    const result = certMaintenanceResult(
      await request(context, base + '/maintenance/records/' + id(identifier), signal),
    )
    if (result.id !== identifier) throw refused()
    return result
  },
  maintenanceRequests: async (context: string, start: number, signal: AbortSignal) => {
    position(start, 1500)
    const value = await request(context, base + '/maintenance/requests?start=' + start, signal)
    if (
      !value ||
      typeof value !== 'object' ||
      !('family' in value) ||
      value.family !== 'cert_maintenance'
    )
      throw refused()
    const page = certPage(
      value,
      start,
      1500,
      certMaintenanceRequest,
      (record) => record.requested_at,
    )
    if (
      page.records.some(
        (r) =>
          (r.limited && !page.limited) ||
          (r.outcome && instant(r.outcome.changed_at) > instant(page.checked_at)),
      )
    )
      throw refused()
    return page
  },
  maintenanceRequest: async (context: string, identifier: string, signal: AbortSignal) => {
    const result = certMaintenanceRequest(
      await request(context, base + '/maintenance/requests/' + id(identifier), signal),
    )
    if (result.id !== identifier) throw refused()
    return result
  },
}
export type CertificateNoticesApi = typeof certificateNoticesApi
export type CertificateAction =
  | { family: 'notice'; preview: CertNoticePreview }
  | { family: 'maintenance'; preview: CertMaintenancePreview }
