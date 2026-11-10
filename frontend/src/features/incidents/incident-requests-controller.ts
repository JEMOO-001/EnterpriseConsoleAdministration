import { incidentRequestsApi } from '../../api/incident-requests.ts'
import type { IncidentRequestRecord, IncidentRequestPage } from '../../api/incident-requests.ts'
interface State {
  page: IncidentRequestPage | null
  record: IncidentRequestRecord | null
  busy: boolean
  error: string | null
}
const empty = (): State => ({ page: null, record: null, busy: false, error: null })
export class IncidentRequestsController {
  private context: string
  private api: typeof incidentRequestsApi
  private state = empty()
  private listeners = new Set<() => void>()
  private pending: AbortController | null = null
  private disposed = false
  constructor(context: string, api = incidentRequestsApi) {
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
  private async run(action: (signal: AbortSignal) => Promise<Partial<State>>) {
    if (this.disposed || this.state.busy) return
    const pending = new AbortController()
    this.pending = pending
    this.update({ busy: true, error: null })
    try {
      const result = await action(pending.signal)
      if (!this.disposed && !pending.signal.aborted) this.update({ ...result, busy: false })
    } catch {
      if (!this.disposed && !pending.signal.aborted)
        this.update({
          busy: false,
          error: 'The incident request is unavailable. Keep earlier outcomes unknown.',
        })
    } finally {
      pending.abort()
      if (this.pending === pending) this.pending = null
    }
  }
  page = (start = 0) =>
    this.run(async (signal) => {
      this.update({ page: null })
      return { page: await this.api.page(this.context, start, signal) }
    })
  inspect = (identifier: string) =>
    this.run(async (signal) => {
      this.update({ record: null })
      return { record: await this.api.record(this.context, identifier, signal) }
    })
  clearRecord = () => {
    if (!this.state.busy) this.update({ record: null })
  }
}
