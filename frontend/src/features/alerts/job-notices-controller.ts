import { maintenanceRequest } from '../../api/maintenance-requests.ts'
import type { MaintenanceRequestRecord } from '../../api/maintenance-requests.ts'
import { jobNoticesApi } from '../../api/job-notices.ts'
import { jobNoticeAttempt } from '../../api/job-attempts.ts'
import type { JobNoticeAttempt, JobAttemptHistory } from '../../api/job-attempts.ts'
import { parseJobFailure } from '../../api/job-failures.ts'
import type { JobFailure } from '../../api/job-failures.ts'
import { refused } from '../../api/alert-contract-values.ts'
import type { MaintenanceChoice } from '../../api/alert-maintenance-contract.ts'
import {
  checkedNotice,
  checkedJobMaintenance,
  jobNoticePreview,
  jobMaintenancePreview,
  instant,
} from '../../api/job-notice-contract.ts'
import type {
  JobNoticePreview,
  JobMaintenancePreview,
  JobMaintenanceResult,
  JobPolicyState,
  JobNoticeHistory,
} from '../../api/job-notice-contract.ts'

export type JobNoticeAction =
  | { family: 'notice'; preview: JobNoticePreview }
  | { family: 'maintenance'; preview: JobMaintenancePreview }
interface NoticeState {
  selected: JobFailure | null
  policy: JobPolicyState | null
  action: JobNoticeAction | null
  uncertain: boolean
  busy: boolean
  error: string | null
  history: JobNoticeHistory | null
  attempts: JobAttemptHistory | null
  inspectedAttempt: JobNoticeAttempt | null
  inspected:
    | { family: 'notice'; preview: JobNoticePreview }
    | { family: 'maintenance'; result: JobMaintenanceResult }
    | null
}
const empty = (): NoticeState => ({
  selected: null,
  policy: null,
  action: null,
  uncertain: false,
  busy: false,
  error: null,
  history: null,
  attempts: null,
  inspectedAttempt: null,
  inspected: null,
})

export class JobNoticesController {
  private state = empty()
  private context: string
  private api: typeof jobNoticesApi
  private request: AbortController | null = null
  private disposed = false
  private listeners = new Set<() => void>()
  constructor(context: string, api = jobNoticesApi) {
    this.context = context
    this.api = api
  }
  snapshot = () => this.state
  subscribe = (listener: () => void) => {
    this.listeners.add(listener)
    return () => {
      this.listeners.delete(listener)
    }
  }
  private update(patch: Partial<NoticeState>) {
    this.state = { ...this.state, ...patch }
    for (const listener of this.listeners) listener()
  }
  activate = () => {
    this.disposed = false
  }
  dispose = () => {
    this.disposed = true
    this.request?.abort()
    this.request = null
    this.update(empty())
  }
  select = (job: JobFailure) => {
    if (this.disposed || this.state.busy || this.state.uncertain || this.state.action) return
    this.update({ selected: parseJobFailure(job, job.finished_at), policy: null, error: null })
  }
  close = () => {
    if (!this.disposed && !this.state.busy && !this.state.uncertain)
      this.update({ action: null, policy: null, error: null })
  }
  private async run(action: (signal: AbortSignal) => Promise<Partial<NoticeState>>) {
    if (this.disposed || this.state.busy) return
    const request = new AbortController()
    this.request = request
    this.update({ busy: true, error: null })
    try {
      const next = await action(request.signal)
      if (!this.disposed && !request.signal.aborted) this.update({ ...next, busy: false })
    } catch (error) {
      if (!this.disposed && !request.signal.aborted)
        this.update({
          busy: false,
          error: error instanceof Error ? error.message : 'The local notice is unavailable.',
        })
    } finally {
      request.abort()
      if (this.request === request) this.request = null
    }
  }
  loadPolicy = () => {
    const job = this.state.selected
    if (!job) return
    if (!this.state.uncertain && this.state.action?.preview.state === 'preview')
      this.update({ action: null })
    return this.run(async (signal) => ({
      policy: await this.api.policy(this.context, job.kind, signal),
    }))
  }
  previewNotice = () => {
    const { selected: job, policy, action, uncertain } = this.state
    if (
      !job ||
      !policy ||
      action ||
      uncertain ||
      (policy.recent_notice_count ?? policy.notice_count) >= 100
    )
      return
    return this.run(async (signal) => {
      const preview = await this.api.preview(this.context, job, policy, signal)
      if (
        preview.state !== 'preview' ||
        JSON.stringify(preview.job) !== JSON.stringify(job) ||
        preview.maintenance_revision !== policy.maintenance.revision
      )
        throw refused()
      return { action: { family: 'notice', preview } }
    })
  }
  previewMaintenance = (choice: MaintenanceChoice) => {
    const { policy, action, uncertain } = this.state
    if (!policy || action || uncertain) return
    return this.run(async (signal) => {
      const preview = await this.api.maintenancePreview(this.context, policy, choice, signal)
      if (
        preview.state !== 'preview' ||
        preview.probe !== policy.probe ||
        preview.revision !== policy.revision ||
        preview.maintenance_revision !== policy.maintenance.revision ||
        preview.action !== choice.action ||
        (choice.action === 'cancel'
          ? preview.window.id !== choice.window_id
          : instant(preview.window.starts_at) !== instant(choice.starts_at) ||
            instant(preview.window.ends_at) !== instant(choice.ends_at) ||
            preview.window.reason !== choice.reason)
      )
        throw refused()
      return { action: { family: 'maintenance', preview } }
    })
  }
  apply = (confirmed: boolean) => {
    const action = this.state.action
    if (confirmed !== true || !action || this.state.uncertain || action.preview.state !== 'preview')
      return
    return this.run(async (signal) => {
      this.update({ uncertain: true })
      if (action.family === 'notice') {
        const result = await this.api.apply(this.context, action.preview.id, signal)
        const preview = checkedNotice(
          jobNoticePreview({ ...action.preview, state: 'applied', result }),
          action.preview,
        )
        return { action: { family: 'notice', preview }, uncertain: false, policy: null }
      }
      const result = await this.api.maintenanceApply(this.context, action.preview.id, signal)
      const preview = checkedJobMaintenance(
        jobMaintenancePreview({ ...action.preview, state: 'applied', result }),
        action.preview,
      )
      return { action: { family: 'maintenance', preview }, uncertain: false, policy: null }
    })
  }
  receipt = () => {
    const action = this.state.action
    if (!action) return
    return this.run(async (signal) => {
      if (action.family === 'notice') {
        const preview = checkedNotice(
          await this.api.receipt(this.context, action.preview.id, signal),
          action.preview,
        )
        return {
          action: { family: 'notice', preview },
          uncertain: preview.state === 'applied' ? false : this.state.uncertain,
        }
      }
      const preview = checkedJobMaintenance(
        await this.api.maintenanceReceipt(this.context, action.preview.id, signal),
        action.preview,
      )
      return {
        action: { family: 'maintenance', preview },
        uncertain: preview.state === 'applied' ? false : this.state.uncertain,
      }
    })
  }
  recover = () => {
    const action = this.state.action
    if (!action) return
    return this.run(async (signal) => {
      if (action.family === 'notice') {
        const preview = checkedNotice(
          await this.api.record(this.context, action.preview.id, signal),
          action.preview,
        )
        if (preview.state !== 'applied') throw refused()
        return { action: { family: 'notice', preview }, uncertain: false, policy: null }
      }
      const result = await this.api.maintenanceRecord(this.context, action.preview.id, signal)
      const preview = checkedJobMaintenance(
        jobMaintenancePreview({ ...action.preview, state: 'applied', result }),
        action.preview,
      )
      return { action: { family: 'maintenance', preview }, uncertain: false, policy: null }
    })
  }
  history = (start = 0) => {
    return this.run(async (signal) => {
      this.update({ history: null })
      return { history: await this.api.history(this.context, start, signal) }
    })
  }
  attempts = (start = 0) =>
    this.run(async (signal) => {
      this.update({ attempts: null })
      return { attempts: await this.api.attempts(this.context, start, signal) }
    })
  clearAttemptInspection = () => {
    if (!this.state.busy) this.update({ inspectedAttempt: null })
  }
  inspectAttempt = (identifier: string) =>
    this.run(async (signal) => {
      this.update({ inspectedAttempt: null })
      return { inspectedAttempt: await this.api.attempt(this.context, identifier, signal) }
    })
  restoreMaintenanceRequest = (value: MaintenanceRequestRecord): boolean => {
    if (this.disposed || this.state.busy) return false
    const current = this.state.action
    if (current && current.family !== 'maintenance') return false
    try {
      const request = maintenanceRequest(value, 'job_maintenance')
      if (request.family !== 'job_maintenance') return false
      const restored: JobMaintenancePreview = request.outcome
        ? { ...request.proposal, state: 'applied', result: request.outcome }
        : request.proposal
      if (current) checkedJobMaintenance(restored, current.preview)
      this.update({
        policy: null,
        error: null,
        inspected: null,
        action: { family: 'maintenance', preview: restored },
        uncertain: request.outcome === null,
      })
      return true
    } catch {
      return false
    }
  }
  restoreAttempt = (value: JobNoticeAttempt) => {
    if (this.disposed || this.state.busy) return
    const current = this.state.action
    if (current && (current.family !== 'notice' || current.preview.id !== value.id)) return
    try {
      const request = jobNoticeAttempt(value)
      const preview = request.outcome ?? request.proposal
      if (current) checkedNotice(preview, current.preview)
      this.update({
        selected: request.proposal.job,
        policy: null,
        error: null,
        action: { family: 'notice', preview },
        uncertain: request.outcome === null,
      })
    } catch {
      this.update({
        error: 'The request does not match the current saved evidence. Keep its outcome unknown.',
      })
    }
  }
  clearInspection = () => {
    if (!this.state.busy) this.update({ inspected: null })
  }
  inspect = (family: 'notice' | 'maintenance', identifier: string) =>
    this.run(async (signal) => {
      this.update({ inspected: null })
      if (family === 'notice') {
        const preview = await this.api.record(this.context, identifier, signal)
        if (preview.state !== 'applied' || !preview.result) throw refused()
        return { inspected: { family, preview } }
      }
      const result = await this.api.maintenanceRecord(this.context, identifier, signal)
      return { inspected: { family, result } }
    })
}
