import { incidentRequest } from '../../api/incident-requests.ts'
import type { IncidentRequestRecord } from '../../api/incident-requests.ts'
import { incidentsApi } from '../../api/incidents.ts'
import type {
  IncidentChoice,
  IncidentDetail,
  IncidentOpenings,
  IncidentPreview,
  IncidentsPage,
} from '../../api/incidents.ts'
import {
  incidentReceipt,
  incidentResultMatches,
  normalizeChoice,
  previewMatchesChoice,
} from '../../api/incident-contract.ts'

export interface IncidentsState {
  list: IncidentsPage | null
  openings: IncidentOpenings | null
  detail: IncidentDetail | null
  preview: IncidentPreview | null
  busy: boolean
  uncertain: boolean
  error: string | null
}
const empty = (): IncidentsState => ({
  list: null,
  openings: null,
  detail: null,
  preview: null,
  busy: false,
  uncertain: false,
  error: null,
})
export class IncidentsController {
  private state = empty()
  private listeners = new Set<() => void>()
  private request: AbortController | null = null
  private disposed = false
  private context: string
  private api: typeof incidentsApi
  constructor(context: string, api = incidentsApi) {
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
  private update(patch: Partial<IncidentsState>) {
    this.state = { ...this.state, ...patch }
    for (const listener of this.listeners) listener()
  }
  private async run(
    action: (signal: AbortSignal) => Promise<Partial<IncidentsState>>,
    applying = false,
  ) {
    if (this.disposed || this.state.busy) return
    const request = new AbortController()
    this.request = request
    this.update({ busy: true, error: null })
    try {
      const result = await action(request.signal)
      if (!this.disposed && !request.signal.aborted) this.update({ ...result, busy: false })
    } catch (error) {
      if (!this.disposed && !request.signal.aborted)
        this.update({
          busy: false,
          uncertain: applying || this.state.uncertain,
          error:
            error instanceof Error
              ? error.message
              : 'Read the private incident records before another change.',
        })
    } finally {
      request.abort()
      if (this.request === request) this.request = null
    }
  }
  private invalidateUnusedPreview() {
    if (!this.state.uncertain && this.state.preview?.state === 'preview')
      this.update({ preview: null })
  }
  load = () =>
    this.run(async (signal) => {
      this.invalidateUnusedPreview()
      this.update({ list: null, openings: null, detail: null })
      const [list, openings] = await Promise.all([
        this.api.list(0, signal),
        this.api.openings(0, signal),
      ])
      return { list, openings }
    })
  listPage = (start: number) =>
    this.run(async (signal) => {
      this.invalidateUnusedPreview()
      this.update({ list: null })
      return { list: await this.api.list(start, signal) }
    })
  openingPage = (start: number) =>
    this.run(async (signal) => {
      this.invalidateUnusedPreview()
      this.update({ openings: null })
      return { openings: await this.api.openings(start, signal) }
    })
  select = (identifier: string, start = 0) =>
    this.run(async (signal) => {
      this.invalidateUnusedPreview()
      this.update({ detail: null })
      const detail = await this.api.detail(identifier, start, signal)
      if (detail.incident.id !== identifier)
        throw new Error('The incident read does not match this selection.')
      return { detail }
    })
  preview = (choice: IncidentChoice) => {
    if (this.state.preview || this.state.uncertain) return Promise.resolve()
    return this.run(async (signal) => {
      const body = normalizeChoice(choice)
      const preview = await this.api.preview(this.context, body, signal)
      if (!previewMatchesChoice(preview, body))
        throw new Error('The incident preview does not match this selection.')
      return { preview }
    })
  }
  apply = () => {
    const preview = this.state.preview
    if (!preview || preview.state !== 'preview' || this.state.uncertain) return Promise.resolve()
    return this.run(async (signal) => {
      const result = await this.api.apply(this.context, preview.id, signal)
      if (!incidentResultMatches(result, preview))
        throw new Error(
          'The saved incident result does not match this preview. Inspect its receipt.',
        )
      return {
        preview: { ...preview, state: 'applied', result },
        uncertain: false,
        list: null,
        openings: null,
        detail: null,
      }
    }, true)
  }
  receipt = () => {
    const preview = this.state.preview
    if (!preview) return Promise.resolve()
    return this.run(async (signal) => {
      const receipt = incidentReceipt(await this.api.receipt(preview.id, signal), preview)
      const applied = receipt.state === 'applied'
      return {
        preview: receipt,
        uncertain: !applied && this.state.uncertain,
        ...(applied ? { list: null, detail: null, openings: null } : {}),
        error:
          !applied && this.state.uncertain
            ? 'This receipt has no applied result. The earlier incident outcome remains unknown.'
            : null,
      }
    })
  }
  record = () => {
    const preview = this.state.preview
    if (!preview) return Promise.resolve()
    return this.run(async (signal) => {
      const result = await this.api.record(preview.id, signal)
      if (!incidentResultMatches(result, preview))
        throw new Error('The durable incident record does not match this preview.')
      return {
        preview: incidentReceipt({ ...preview, state: 'applied', result }, preview),
        uncertain: false,
        list: null,
        openings: null,
        detail: null,
      }
    })
  }
  restoreRequest = (value: IncidentRequestRecord): boolean => {
    if (this.disposed || this.state.busy) return false
    try {
      const request = incidentRequest(value)
      const restored: IncidentPreview = request.outcome
        ? { ...request.proposal, state: 'applied', result: request.outcome }
        : request.proposal
      if (this.state.preview) incidentReceipt(restored, this.state.preview)
      this.update({
        preview: restored,
        uncertain: request.outcome === null,
        list: null,
        openings: null,
        detail: null,
        error: null,
      })
      return true
    } catch {
      return false
    }
  }
  discard = () => {
    if (!this.state.busy && !this.state.uncertain) this.update({ preview: null, error: null })
  }
  activate = () => {
    this.disposed = false
    return this.load()
  }
  dispose = () => {
    this.disposed = true
    this.request?.abort()
    this.listeners.clear()
    this.state = empty()
  }
}
