import {
  alertsApi,
  alertArchiveApi,
  maintenanceApi,
  ALERT_REVISION_LIMIT,
  canPreviewRule,
} from '../../api/alerts.ts'
import type {
  ArchivePreview,
  HistoryView,
  MaintenancePreview,
  MaintenanceChoice,
} from '../../api/alerts.ts'
import {
  checkedMaintenanceReceipt,
  maintenanceResultMatches,
} from '../../api/alert-maintenance-contract.ts'
import { archiveResultMatches, checkedArchiveReceipt } from '../../api/alert-archive-contract.ts'
import { maintenanceRequest } from '../../api/maintenance-requests.ts'
import type { MaintenanceRequestRecord } from '../../api/maintenance-requests.ts'
import { archiveRequest } from '../../api/archive-requests.ts'
import type { ArchiveRequestRecord } from '../../api/archive-requests.ts'
import { ConsoleReadError } from '../../api/session-read.ts'
import { alertRecordsApi } from '../../api/alert-records.ts'
import { alertEvidence } from '../../api/alert-evaluation-contract.ts'
import { evaluationRequest, sameEvaluationProposal } from '../../api/evaluation-requests.ts'
import type { EvaluationRequest } from '../../api/evaluation-requests.ts'
import type { AlertsStatus, AlertHistory, Evaluation, Preview, Probe } from '../../api/alerts.ts'

function matchesEvaluation(result: Evaluation | null, preview: Preview): boolean {
  if (!result) return false
  return (
    result.probe === preview.probe &&
    result.revision === preview.revision + 1 &&
    result.evidence?.anchor_id === preview.evidence.anchor_id &&
    result.outcome === preview.proposed &&
    (result.suppressed ?? false) === (preview.suppressed ?? false) &&
    (result.maintenance_window_id ?? null) === (preview.maintenance_window_id ?? null)
  )
}

function checkedReceipt(receipt: Preview, preview: Preview): Preview {
  const applied = receipt.state === 'applied'
  const validState = applied
    ? matchesEvaluation(receipt.result, preview)
    : ['preview', 'expired'].includes(receipt.state) &&
      receipt.result === null &&
      preview.state !== 'applied'
  if (
    receipt.id !== preview.id ||
    receipt.probe !== preview.probe ||
    receipt.revision !== preview.revision ||
    receipt.evidence?.anchor_id !== preview.evidence.anchor_id ||
    receipt.proposed !== preview.proposed ||
    (receipt.maintenance_revision ?? 0) !== (preview.maintenance_revision ?? 0) ||
    (receipt.suppressed ?? false) !== (preview.suppressed ?? false) ||
    (receipt.maintenance_window_id ?? null) !== (preview.maintenance_window_id ?? null) ||
    !validState
  )
    throw new Error('The receipt does not match this preview. Review the current alert status.')
  return receipt
}

export interface UnknownEvaluation {
  previewId: string
  probe: Probe
  revision: number
  anchorId: string
  reason: 'missing' | 'nonterminal'
  statusCheckedAt: string
  historyCheckedAt: string
}

export interface DismissalReview extends UnknownEvaluation {
  sequence: number
}

// Validate the bounded read witness, without inferring commit or noncommit from its contents.
// Successful-response DTO parsing for the rest of the Alerts UI remains a separate boundary.
function validReadWitness(status: AlertsStatus, history: AlertHistory, preview: Preview): boolean {
  const instant = (value: unknown) =>
    typeof value === 'string' &&
    /(Z|[+-]\d{2}:\d{2})$/.test(value) &&
    Number.isFinite(Date.parse(value))
  const identifier = (value: unknown) => typeof value === 'string' && /^[0-9a-f]{32}$/.test(value)
  return !!(
    status &&
    history &&
    (status.latest_job_id === null || identifier(status.latest_job_id)) &&
    instant(status.checked_at) &&
    instant(history.checked_at) &&
    Array.isArray(status.rules) &&
    status.rules.length === 2 &&
    ['portal', 'sharing'].every(
      (probe) =>
        status.rules.filter(
          (rule) =>
            rule &&
            rule.probe === probe &&
            Number.isInteger(rule.revision) &&
            rule.revision >= 0 &&
            rule.revision <= ALERT_REVISION_LIMIT,
        ).length === 1,
    ) &&
    status.rules.some(
      (rule) => rule.probe === preview.probe && rule.revision >= preview.revision,
    ) &&
    Array.isArray(history.events) &&
    history.events.length <= 20 &&
    history.events.every(
      (event) =>
        event &&
        identifier(event.id) &&
        ['portal', 'sharing'].includes(event.probe) &&
        Number.isInteger(event.revision) &&
        event.revision > 0 &&
        event.revision <= ALERT_REVISION_LIMIT &&
        instant(event.evaluated_at) &&
        identifier(event.evidence?.anchor_id) &&
        ['opened', 'recovered', 'unchanged', 'unknown'].includes(event.outcome) &&
        typeof event.inbox === 'boolean',
    ) &&
    [-1, 20].includes(history.next_start)
  )
}

export interface AlertsState {
  status: AlertsStatus | null
  history: AlertHistory | null
  preview: Preview | null
  archive: ArchivePreview | null
  maintenance: MaintenancePreview | null
  historyView: HistoryView
  busy: boolean
  uncertain: boolean
  recovery: DismissalReview | null
  unresolved: UnknownEvaluation[]
  error: string | null
}

export class AlertsController {
  private state: AlertsState = {
    status: null,
    history: null,
    preview: null,
    archive: null,
    maintenance: null,
    historyView: 'recent',
    busy: false,
    uncertain: false,
    recovery: null,
    unresolved: [],
    error: null,
  }
  private reviewSequence = 0
  private listeners = new Set<() => void>()
  private request: AbortController | null = null
  private disposed = false
  private context: string
  private api: typeof alertsApi
  private archives: typeof alertArchiveApi
  private maintenanceApi: typeof maintenanceApi
  private outcomes: typeof alertRecordsApi
  constructor(
    context: string,
    api = alertsApi,
    archives = alertArchiveApi,
    maintenance = maintenanceApi,
    outcomes = alertRecordsApi,
  ) {
    this.context = context
    this.api = api
    this.archives = archives
    this.maintenanceApi = maintenance
    this.outcomes = outcomes
  }
  snapshot = () => this.state
  subscribe = (listener: () => void) => {
    this.listeners.add(listener)
    return () => {
      this.listeners.delete(listener)
    }
  }
  private update(patch: Partial<AlertsState>) {
    this.state = { ...this.state, ...patch }
    for (const listener of this.listeners) listener()
  }
  private async run(
    action: (signal: AbortSignal) => Promise<Partial<AlertsState>>,
    applying = false,
  ) {
    if (this.disposed || this.state.busy) return
    const request = new AbortController()
    this.request = request
    this.update({ busy: true, error: null, recovery: null })
    try {
      const result = await action(request.signal)
      if (!this.disposed && !request.signal.aborted) this.update({ ...result, busy: false })
    } catch (error) {
      if (!this.disposed && !request.signal.aborted)
        this.update({
          busy: false,
          uncertain: applying || this.state.uncertain,
          error: error instanceof Error ? error.message : 'Inspect alert status before continuing.',
        })
    } finally {
      // Promise.all can fail while a sibling read is still pending. Revoke its late response.
      request.abort()
      if (this.request === request) this.request = null
    }
  }
  load = () =>
    this.run(async (signal) => {
      this.update({
        status: null,
        history: null,
        ...(!this.state.uncertain && this.state.maintenance?.state === 'preview'
          ? { maintenance: null }
          : {}),
        ...(!this.state.uncertain && this.state.archive?.state === 'preview'
          ? { archive: null }
          : {}),
      })
      const [status, history] = await Promise.all([
        this.api.status(signal),
        this.api.history(0, signal),
      ])
      // Reads neither resolve uncertainty nor authorize dismissal without a new bound review.
      return { status, history, historyView: 'recent' }
    })
  preview = (probe: Probe) => {
    const status = this.state.status
    if (
      this.state.preview ||
      this.state.archive ||
      this.state.maintenance ||
      this.state.uncertain ||
      !status?.latest_job_id
    )
      return Promise.resolve()
    const rule = status.rules.find((rule) => rule.probe === probe)
    if (!rule || !canPreviewRule(rule)) return Promise.resolve()
    const anchor = status.latest_job_id
    return this.run(async (signal) => {
      const preview = await this.api.preview(this.context, probe, anchor, rule.revision, signal)
      if (
        preview.probe !== probe ||
        preview.revision !== rule.revision ||
        (preview.maintenance_revision ?? 0) !== (rule.maintenance?.revision ?? 0) ||
        preview.evidence.anchor_id !== anchor ||
        preview.state !== 'preview' ||
        preview.result !== null ||
        this.state.unresolved.some((item) => item.previewId === preview.id)
      )
        throw new Error('The preview does not match this policy and saved job. Load status again.')
      return { preview }
    })
  }
  apply = () => {
    const preview = this.state.preview
    if (!preview || preview.state !== 'preview' || this.state.uncertain) return Promise.resolve()
    return this.run(async (signal) => {
      const result = await this.api.apply(this.context, preview.id, signal)
      if (!matchesEvaluation(result, preview))
        throw new Error('The returned evaluation does not match this preview. Inspect its receipt.')
      return { preview: { ...preview, state: 'applied', result }, uncertain: false }
    }, true)
  }
  receipt = () => {
    const preview = this.state.preview
    if (!preview) return Promise.resolve()
    return this.run(async (signal) => {
      const receipt = checkedReceipt(await this.api.receipt(preview.id, signal), preview)
      const applied = receipt.state === 'applied'
      // A receipt without a committed result cannot prove an earlier request will never commit.
      const uncertain = !applied && this.state.uncertain
      return {
        preview: receipt,
        uncertain,
        error: uncertain
          ? 'The receipt has no applied result. The earlier outcome remains unknown.'
          : null,
      }
    })
  }
  record = () => {
    const preview = this.state.preview
    if (!preview) return Promise.resolve()
    return this.run(async (signal) => {
      const saved = await this.outcomes.record(this.context, preview.id, signal)
      const receipt = checkedReceipt(saved.preview, preview)
      if (
        receipt.state !== 'applied' ||
        receipt.result === null ||
        receipt.created_at !== preview.created_at ||
        receipt.expires_at !== preview.expires_at ||
        JSON.stringify(alertEvidence(receipt.evidence)) !==
          JSON.stringify(alertEvidence(preview.evidence))
      )
        throw new Error('The durable record does not prove this evaluation committed.')
      return { preview: receipt, uncertain: false, status: null, history: null }
    })
  }
  restoreArchiveRequest = (value: ArchiveRequestRecord): boolean => {
    if (this.disposed || this.state.busy || this.state.preview || this.state.maintenance)
      return false
    try {
      const request = archiveRequest(value)
      const restored: ArchivePreview = request.outcome
        ? { ...request.proposal, state: 'applied', result: request.outcome }
        : request.proposal
      if (this.state.archive) checkedArchiveReceipt(restored, this.state.archive)
      this.update({
        archive: restored,
        uncertain: request.outcome === null,
        status: null,
        history: null,
        recovery: null,
        error: null,
      })
      return true
    } catch {
      return false
    }
  }
  restoreMaintenanceRequest = (value: MaintenanceRequestRecord): boolean => {
    if (this.disposed || this.state.busy || this.state.preview || this.state.archive) return false
    try {
      const request = maintenanceRequest(value, 'maintenance')
      if (request.family !== 'maintenance') return false
      const restored: MaintenancePreview = request.outcome
        ? { ...request.proposal, state: 'applied', result: request.outcome }
        : request.proposal
      const current = this.state.maintenance
      if (current) {
        checkedMaintenanceReceipt(restored, current)
        if (
          current.state === 'applied' &&
          JSON.stringify(current.result) !== JSON.stringify(restored.result)
        )
          return false
      }
      this.update({
        maintenance: restored,
        uncertain: request.outcome === null,
        status: null,
        history: null,
        recovery: null,
        error: null,
      })
      return true
    } catch {
      return false
    }
  }
  restoreRequest = (value: EvaluationRequest): boolean => {
    if (this.disposed || this.state.busy || this.state.archive || this.state.maintenance)
      return false
    try {
      const request = evaluationRequest(value)
      const current = this.state.preview
      if (
        current &&
        (current.id !== request.id || !sameEvaluationProposal(current, request.proposal))
      )
        return false
      if (
        current?.state === 'applied' &&
        (!request.outcome ||
          JSON.stringify(current.result) !== JSON.stringify(request.outcome.result))
      )
        return false
      this.update({
        preview: request.outcome ?? request.proposal,
        uncertain: request.outcome === null,
        status: null,
        history: null,
        recovery: null,
        error: null,
        unresolved: this.state.unresolved.filter((item) => item.previewId !== request.id),
      })
      return true
    } catch {
      return false
    }
  }
  inspectForDismissal = () => {
    const preview = this.state.preview
    if (!preview || !this.state.uncertain || this.state.unresolved.length >= 8)
      return Promise.resolve()
    return this.run(async (signal) => {
      let reason: UnknownEvaluation['reason'] = 'nonterminal'
      try {
        const receipt = checkedReceipt(await this.api.receipt(preview.id, signal), preview)
        if (receipt.state === 'applied') return { preview: receipt, uncertain: false }
      } catch (error) {
        if (!(error instanceof ConsoleReadError) || error.status !== 404) throw error
        reason = 'missing'
      }
      signal.throwIfAborted()
      const { status, history } = await this.api.inspection(this.context, signal)
      if (!validReadWitness(status, history, preview))
        throw new Error('The local records could not be verified. Keep this outcome unknown.')
      return {
        status,
        history,
        historyView: 'recent',
        recovery: {
          previewId: preview.id,
          probe: preview.probe,
          revision: preview.revision,
          anchorId: preview.evidence.anchor_id,
          reason,
          statusCheckedAt: status.checked_at,
          historyCheckedAt: history.checked_at,
          sequence: ++this.reviewSequence,
        },
      }
    })
  }
  dismissUnknown = (review: DismissalReview, acknowledged: boolean) => {
    const preview = this.state.preview
    if (
      this.disposed ||
      this.state.busy ||
      acknowledged !== true ||
      !this.state.uncertain ||
      !preview ||
      !review ||
      this.state.recovery !== review ||
      review.previewId !== preview.id ||
      review.probe !== preview.probe ||
      review.revision !== preview.revision ||
      review.anchorId !== preview.evidence.anchor_id ||
      this.state.unresolved.length >= 8
    )
      return
    const { sequence: _sequence, ...reference } = review
    this.update({
      preview: null,
      status: null,
      history: null,
      recovery: null,
      uncertain: false,
      error: null,
      unresolved: [...this.state.unresolved, reference],
    })
  }
  previewArchive = (probe: Probe) => {
    if (this.state.preview || this.state.archive || this.state.maintenance || this.state.uncertain)
      return Promise.resolve()
    const rule = this.state.status?.rules.find((rule) => rule.probe === probe)
    if (!rule || rule.retained_evaluations === undefined || rule.archived_evaluations === undefined)
      return Promise.resolve()
    return this.run(async (signal) => {
      const archive = await this.archives.preview(this.context, probe, rule.revision, signal)
      if (
        archive.probe !== probe ||
        archive.revision !== rule.revision ||
        archive.retained_evaluations !== rule.retained_evaluations ||
        archive.archived_evaluations !== rule.archived_evaluations ||
        archive.active_alert !== rule.active_alert ||
        archive.latest_event_id !== rule.last_evaluation?.id ||
        archive.state !== 'preview' ||
        archive.result !== null
      )
        throw new Error('The archive preview does not match the current policy. Load status again.')
      return { archive }
    })
  }
  applyArchive = () => {
    const archive = this.state.archive
    if (!archive || archive.state !== 'preview' || this.state.uncertain) return Promise.resolve()
    return this.run(async (signal) => {
      const result = await this.archives.apply(this.context, archive.id, signal)
      if (!archiveResultMatches(result, archive))
        throw new Error(
          'The returned archive result does not match its preview. Inspect its receipt.',
        )
      return {
        archive: { ...archive, state: 'applied', result },
        uncertain: false,
        status: null,
        history: null,
      }
    }, true)
  }
  archiveReceipt = () => {
    const archive = this.state.archive
    if (!archive) return Promise.resolve()
    return this.run(async (signal) => {
      const receipt = checkedArchiveReceipt(
        await this.archives.receipt(archive.id, signal),
        archive,
      )
      const applied = receipt.state === 'applied'
      return {
        archive: receipt,
        uncertain: !applied && this.state.uncertain,
        ...(applied ? { status: null, history: null } : {}),
        error:
          !applied && this.state.uncertain
            ? 'This receipt has no applied archive result. The earlier outcome remains unknown.'
            : null,
      }
    })
  }
  archiveRecord = () => {
    const archive = this.state.archive
    if (!archive) return Promise.resolve()
    return this.run(async (signal) => {
      const result = await this.archives.record(archive.id, signal)
      if (!archiveResultMatches(result, archive))
        throw new Error('The durable archive record does not match this preview.')
      return {
        archive: { ...archive, state: 'applied', result },
        uncertain: false,
        status: null,
        history: null,
      }
    })
  }
  previewMaintenance = (probe: Probe, choice: MaintenanceChoice) => {
    if (this.state.preview || this.state.archive || this.state.maintenance || this.state.uncertain)
      return Promise.resolve()
    const rule = this.state.status?.rules.find((rule) => rule.probe === probe)
    if (!rule?.maintenance) return Promise.resolve()
    return this.run(async (signal) => {
      const maintenance = await this.maintenanceApi.preview(
        this.context,
        probe,
        rule.revision,
        rule.maintenance!.revision,
        choice,
        signal,
      )
      if (
        maintenance.probe !== probe ||
        maintenance.revision !== rule.revision ||
        maintenance.maintenance_revision !== rule.maintenance!.revision ||
        maintenance.action !== choice.action ||
        maintenance.state !== 'preview' ||
        maintenance.result !== null ||
        (choice.action === 'schedule'
          ? maintenance.window.reason !== choice.reason ||
            Date.parse(maintenance.window.starts_at) !== Date.parse(choice.starts_at) ||
            Date.parse(maintenance.window.ends_at) !== Date.parse(choice.ends_at)
          : maintenance.window.id !== choice.window_id)
      )
        throw new Error('The maintenance preview does not match this selection. Load status again.')
      return { maintenance }
    })
  }
  applyMaintenance = () => {
    const maintenance = this.state.maintenance
    if (!maintenance || maintenance.state !== 'preview' || this.state.uncertain)
      return Promise.resolve()
    return this.run(async (signal) => {
      const result = await this.maintenanceApi.apply(this.context, maintenance.id, signal)
      if (!maintenanceResultMatches(result, maintenance))
        throw new Error('The maintenance result does not match its preview. Inspect its receipt.')
      return {
        maintenance: { ...maintenance, state: 'applied', result },
        uncertain: false,
        status: null,
        history: null,
      }
    }, true)
  }
  maintenanceReceipt = () => {
    const maintenance = this.state.maintenance
    if (!maintenance) return Promise.resolve()
    return this.run(async (signal) => {
      const receipt = checkedMaintenanceReceipt(
        await this.maintenanceApi.receipt(maintenance.id, signal),
        maintenance,
      )
      const applied = receipt.state === 'applied'
      return {
        maintenance: receipt,
        uncertain: !applied && this.state.uncertain,
        ...(applied ? { status: null, history: null } : {}),
        error:
          !applied && this.state.uncertain
            ? 'The maintenance outcome remains unknown. Inspect its exact durable record.'
            : null,
      }
    })
  }
  maintenanceRecord = () => {
    const maintenance = this.state.maintenance
    if (!maintenance) return Promise.resolve()
    return this.run(async (signal) => {
      const result = await this.maintenanceApi.record(maintenance.id, signal)
      if (!maintenanceResultMatches(result, maintenance))
        throw new Error('The maintenance record does not match this preview.')
      return {
        maintenance: { ...maintenance, state: 'applied', result },
        uncertain: false,
        status: null,
        history: null,
      }
    })
  }
  page = (start: number, view: HistoryView = this.state.historyView) =>
    this.run(async (signal) => {
      this.update({ history: null })
      const history = await this.api.history(start, signal, view)
      if ((history.view ?? 'recent') !== view)
        throw new Error('The history view does not match this request.')
      return { history, historyView: view }
    })
  discard = () => {
    if (!this.state.busy && !this.state.uncertain)
      this.update({ preview: null, archive: null, maintenance: null, error: null })
  }
  activate = () => {
    this.disposed = false
    return this.load()
  }
  dispose = () => {
    this.disposed = true
    this.request?.abort()
    this.listeners.clear()
    this.state = {
      status: null,
      history: null,
      preview: null,
      archive: null,
      maintenance: null,
      historyView: 'recent',
      busy: false,
      uncertain: false,
      recovery: null,
      unresolved: [],
      error: null,
    }
  }
}
