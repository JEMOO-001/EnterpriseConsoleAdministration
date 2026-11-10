import { authApi } from './auth.ts'
import { jobNoticeAttempt, jobAttemptHistory } from './job-attempts.ts'
import { readPrivateAlert, changePrivateAlert } from './alerts.ts'
import { ConsoleReadError } from './session-read.ts'
import { id, integer, refused } from './alert-contract-values.ts'
import {
  jobPolicies,
  jobNoticePreview,
  jobNoticeResult,
  jobPolicy,
  jobNoticeHistory,
  jobMaintenancePreview,
  jobMaintenanceResult,
} from './job-notice-contract.ts'
import type { JobFailure } from './job-failures.ts'
import type { MaintenanceChoice } from './alert-maintenance-contract.ts'
import type { JobPolicyState } from './job-notice-contract.ts'

const base = '/api/alerts/job-notices'
class JobNoticeAccountChanged extends Error {
  constructor() {
    super('The signed-in account changed. Read the local notice records again.')
  }
}
async function request(context: string, path: string, signal: AbortSignal, body?: object) {
  const verify = async () => {
    signal.throwIfAborted()
    const session = await authApi.session(signal)
    signal.throwIfAborted()
    if (session.state !== 'authenticated' || session.context_id !== context)
      throw new JobNoticeAccountChanged()
  }
  const fallback =
    'The local notice request could not finish. Keep uncertain saves locked and inspect the exact saved record.'
  try {
    await verify()
    const value =
      body === undefined
        ? await readPrivateAlert<unknown>(path, signal, fallback)
        : await changePrivateAlert<unknown>(context, path, body, signal, fallback)
    await verify()
    return value
  } catch (error) {
    signal.throwIfAborted()
    if (error instanceof JobNoticeAccountChanged) throw error
    if (error instanceof ConsoleReadError) throw new ConsoleReadError(error.status, fallback)
    throw new Error(fallback)
  }
}
function position(start: number, maximum = 1080) {
  integer(start, 0, maximum)
  if (start % 20) throw refused()
}
export const jobNoticesApi = {
  attempts: async (context: string, start: number, signal: AbortSignal) => {
    position(start, 1240)
    return jobAttemptHistory(
      await request(context, base + '/attempts?start=' + start, signal),
      start,
    )
  },
  attempt: async (context: string, identifier: string, signal: AbortSignal) => {
    const record = jobNoticeAttempt(
      await request(context, base + '/attempts/' + id(identifier), signal),
    )
    if (record.id !== identifier) throw refused()
    return record
  },
  policy: async (context: string, kind: JobFailure['kind'], signal: AbortSignal) => {
    if (!Object.hasOwn(jobPolicies, kind)) throw refused()
    return jobPolicy(await request(context, base + '/policies/' + kind, signal), kind)
  },
  preview: async (context: string, job: JobFailure, policy: JobPolicyState, signal: AbortSignal) =>
    jobNoticePreview(
      await request(context, base + '/preview', signal, {
        job_id: id(job.id),
        maintenance_revision: policy.maintenance.revision,
      }),
    ),
  apply: async (context: string, identifier: string, signal: AbortSignal) =>
    jobNoticeResult(
      await request(context, base + '/apply', signal, {
        preview_id: id(identifier),
        confirm: true,
      }),
    ),
  receipt: async (context: string, identifier: string, signal: AbortSignal) =>
    jobNoticePreview(await request(context, base + '/previews/' + id(identifier), signal)),
  record: async (context: string, identifier: string, signal: AbortSignal) => {
    const result = jobNoticePreview(
      await request(context, base + '/records/' + id(identifier), signal),
    )
    if (result.id !== identifier || result.state !== 'applied') throw refused()
    return result
  },
  history: async (context: string, start: number, signal: AbortSignal) => {
    position(start)
    return jobNoticeHistory(await request(context, base + '/history?start=' + start, signal), start)
  },
  maintenancePreview: async (
    context: string,
    policy: JobPolicyState,
    choice: MaintenanceChoice,
    signal: AbortSignal,
  ) =>
    jobMaintenancePreview(
      await request(context, base + '/maintenance/preview', signal, {
        ...choice,
        probe: policy.probe,
        revision: policy.revision,
        maintenance_revision: policy.maintenance.revision,
      }),
    ),
  maintenanceApply: async (context: string, identifier: string, signal: AbortSignal) =>
    jobMaintenanceResult(
      await request(context, base + '/maintenance/apply', signal, {
        preview_id: id(identifier),
        confirm: true,
      }),
    ),
  maintenanceReceipt: async (context: string, identifier: string, signal: AbortSignal) =>
    jobMaintenancePreview(
      await request(context, base + '/maintenance/previews/' + id(identifier), signal),
    ),
  maintenanceRecord: async (context: string, identifier: string, signal: AbortSignal) => {
    const result = jobMaintenanceResult(
      await request(context, base + '/maintenance/records/' + id(identifier), signal),
    )
    if (result.id !== identifier) throw refused()
    return result
  },
}
