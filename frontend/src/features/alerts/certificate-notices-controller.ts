import { certificateNoticesApi } from '../../api/certificate-notices.ts'
import type { CertificateAction, CertificateNoticesApi } from '../../api/certificate-notices.ts'
import {
  certPreview,
  checkedCert,
  certMaintenancePreview,
  checkedCertMaintenance,
  certRequest,
  certMaintenanceRequest,
} from '../../api/certificate-notice-contract.ts'
import type {
  CertPolicy,
  CertNoticePreview,
  CertRequest,
  CertMaintenanceRequest,
  CertPage,
} from '../../api/certificate-notice-contract.ts'
import { id, instant, refused, RefusedResponse } from '../../api/alert-contract-values.ts'
import { ConsoleReadError } from '../../api/session-read.ts'
import type { MaintenanceChoice } from '../../api/alert-maintenance-contract.ts'
type Family = 'notice' | 'maintenance'
const unavailable =
  'The private certificate request is unavailable. Keep uncertain outcomes unknown and inspect exact records.'
// Only a refusal this app wrote is shown to the operator; any other error text can
// carry upstream detail, so it is replaced with the safe message.
const operatorError = (error: unknown) =>
  error instanceof ConsoleReadError || error instanceof RefusedResponse
    ? error.message
    : unavailable

interface State {
  selection: { job_id: string; target: string } | null
  policy: CertPolicy | null
  action: CertificateAction | null
  uncertain: boolean
  busy: boolean
  error: string | null
  history: CertPage<CertNoticePreview> | null
  requests: CertPage<CertRequest> | CertPage<CertMaintenanceRequest> | null
  requestFamily: Family
  inspected: CertRequest | CertMaintenanceRequest | null
}
const empty = (): State => ({
  selection: null,
  policy: null,
  action: null,
  uncertain: false,
  busy: false,
  error: null,
  history: null,
  requests: null,
  requestFamily: 'notice',
  inspected: null,
})
export class CertificateNoticesController {
  private context: string
  private api: CertificateNoticesApi
  private state = empty()
  private listeners = new Set<() => void>()
  private pending: AbortController | null = null
  private disposed = false
  constructor(context: string, api: CertificateNoticesApi = certificateNoticesApi) {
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
  private update(patch: Partial<State>) {
    this.state = { ...this.state, ...patch }
    for (const listener of this.listeners) listener()
  }
  activate = () => {
    this.disposed = false
  }
  dispose = () => {
    this.disposed = true
    this.pending?.abort()
    this.pending = null
    this.update(empty())
  }
  select = (job: string, target: string) => {
    if (this.disposed || this.state.busy || this.state.action || this.state.uncertain) return false
    try {
      id(job)
      if (!/^[a-z][a-z0-9_-]{0,47}$/.test(target)) throw refused()
    } catch {
      return false
    }
    this.update({ selection: { job_id: job, target }, policy: null, error: null })
    return true
  }
  clearSelection = () => {
    if (!this.disposed && !this.state.busy && !this.state.action && !this.state.uncertain)
      this.update({ selection: null, policy: null })
  }
  close = () => {
    if (!this.disposed && !this.state.busy && !this.state.uncertain)
      this.update({ action: null, policy: null, error: null })
  }
  private async run(action: (signal: AbortSignal) => Promise<Partial<State>>) {
    if (this.disposed || this.state.busy) return
    const pending = new AbortController()
    this.pending = pending
    this.update({ busy: true, error: null })
    try {
      const patch = await action(pending.signal)
      if (!this.disposed && !pending.signal.aborted) this.update({ ...patch, busy: false })
    } catch (error) {
      if (!this.disposed && !pending.signal.aborted)
        this.update({
          busy: false,
          error: operatorError(error),
        })
    } finally {
      pending.abort()
      if (this.pending === pending) this.pending = null
    }
  }
  loadPolicy = () => {
    if (!this.state.uncertain && this.state.action?.preview.state === 'preview')
      this.update({ action: null })
    return this.run(async (signal) => ({ policy: await this.api.policy(this.context, signal) }))
  }
  previewNotice = () => {
    const { selection, policy, action, uncertain } = this.state
    if (
      !selection ||
      !policy ||
      action ||
      uncertain ||
      (policy.recent_notice_count ?? policy.revision) >= 100
    )
      return
    return this.run(async (signal) => {
      const preview = await this.api.preview(
        this.context,
        selection.job_id,
        selection.target,
        policy,
        signal,
      )
      const window = policy.maintenance.window
      const expected =
        window &&
        window.cancelled_at === null &&
        instant(window.starts_at) <= instant(preview.created_at) &&
        instant(preview.created_at) < instant(window.ends_at)
          ? window.id
          : null
      if (
        preview.state !== 'preview' ||
        preview.source.job_id !== selection.job_id ||
        preview.source.evidence.target !== selection.target ||
        preview.revision !== policy.revision ||
        preview.maintenance_revision !== policy.maintenance.revision ||
        preview.maintenance_window_id !== expected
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
        const preview = checkedCert(
          certPreview({ ...action.preview, state: 'applied', result }),
          action.preview,
        )
        return { action: { family: 'notice', preview }, uncertain: false, policy: null }
      }
      const result = await this.api.maintenanceApply(this.context, action.preview.id, signal)
      const preview = checkedCertMaintenance(
        certMaintenancePreview({ ...action.preview, state: 'applied', result }),
        action.preview,
      )
      return { action: { family: 'maintenance', preview }, uncertain: false, policy: null }
    })
  }
  recheck = (durable = false) => {
    const action = this.state.action
    if (!action) return
    return this.run(async (signal) => {
      if (action.family === 'notice') {
        const value = durable
          ? await this.api.record(this.context, action.preview.id, signal)
          : await this.api.receipt(this.context, action.preview.id, signal)
        const preview = checkedCert(value, action.preview)
        return {
          action: { family: 'notice', preview },
          uncertain: preview.state === 'applied' ? false : this.state.uncertain,
        }
      }
      const value = durable
        ? certMaintenancePreview({
            ...action.preview,
            state: 'applied',
            result: await this.api.maintenanceRecord(this.context, action.preview.id, signal),
          })
        : await this.api.maintenanceReceipt(this.context, action.preview.id, signal)
      const preview = checkedCertMaintenance(value, action.preview)
      return {
        action: { family: 'maintenance', preview },
        uncertain: preview.state === 'applied' ? false : this.state.uncertain,
      }
    })
  }
  history = (start = 0) =>
    this.run(async (signal) => {
      this.update({ history: null })
      return { history: await this.api.history(this.context, start, signal) }
    })
  requests = (family: Family, start = 0) =>
    this.run(async (signal) => {
      this.update({ requests: null, requestFamily: family })
      return {
        requests:
          family === 'notice'
            ? await this.api.requests(this.context, start, signal)
            : await this.api.maintenanceRequests(this.context, start, signal),
      }
    })
  inspect = (family: Family, identifier: string) =>
    this.run(async (signal) => {
      this.update({ inspected: null })
      return {
        inspected:
          family === 'notice'
            ? await this.api.request(this.context, identifier, signal)
            : await this.api.maintenanceRequest(this.context, identifier, signal),
      }
    })
  clearInspection = () => {
    if (!this.state.busy) this.update({ inspected: null })
  }
  restoreSaved = (value: CertNoticePreview): boolean => {
    if (this.disposed || this.state.busy) return false
    try {
      const preview = certPreview(value)
      if (preview.state !== 'applied') return false
      if (this.state.action) {
        if (this.state.action.family !== 'notice') return false
        checkedCert(preview, this.state.action.preview)
      }
      this.update({
        action: { family: 'notice', preview },
        uncertain: false,
        policy: null,
        error: null,
      })
      return true
    } catch {
      return false
    }
  }
  restore = (value: CertRequest | CertMaintenanceRequest): boolean => {
    if (this.disposed || this.state.busy) return false
    try {
      const family: Family = 'family' in value ? 'maintenance' : 'notice'
      const request = family === 'notice' ? certRequest(value) : certMaintenanceRequest(value)
      const restored = request.outcome
        ? { ...request.proposal, state: 'applied', result: request.outcome }
        : request.proposal
      let action: CertificateAction
      if (family === 'notice') {
        const preview = certPreview(restored)
        if (this.state.action) {
          if (this.state.action.family !== 'notice') return false
          checkedCert(preview, this.state.action.preview)
        }
        action = { family: 'notice', preview }
      } else {
        const preview = certMaintenancePreview(restored)
        if (this.state.action) {
          if (this.state.action.family !== 'maintenance') return false
          checkedCertMaintenance(preview, this.state.action.preview)
        }
        action = { family: 'maintenance', preview }
      }
      this.update({ action, uncertain: request.outcome === null, policy: null, error: null })
      return true
    } catch {
      return false
    }
  }
}
