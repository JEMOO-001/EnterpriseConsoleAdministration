import { alertRecordsApi } from '../../api/alert-records.ts'
import type { SavedOutcome, SavedOutcomePage } from '../../api/alert-records.ts'

interface RecordsState {
  page: SavedOutcomePage | null
  record: SavedOutcome | null
  busy: boolean
  error: string | null
}
const empty = (): RecordsState => ({ page: null, record: null, busy: false, error: null })
export class AlertRecordsController {
  private state = empty()
  private context: string
  private api: typeof alertRecordsApi
  private request: AbortController | null = null
  private disposed = false
  private listeners = new Set<() => void>()
  constructor(context: string, api = alertRecordsApi) {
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
  private update(patch: Partial<RecordsState>) {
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
  private async run(action: (signal: AbortSignal) => Promise<Partial<RecordsState>>) {
    if (this.disposed || this.state.busy) return
    const request = new AbortController()
    this.request = request
    this.update({ busy: true, error: null, record: null })
    try {
      const value = await action(request.signal)
      if (!this.disposed && !request.signal.aborted) this.update({ ...value, busy: false })
    } catch (error) {
      if (!this.disposed && !request.signal.aborted)
        this.update({
          busy: false,
          error: error instanceof Error ? error.message : 'The recorded outcome is unavailable.',
        })
    } finally {
      request.abort()
      if (this.request === request) this.request = null
    }
  }
  page = (start = 0) =>
    this.run(async (signal) => {
      this.update({ page: null })
      return { page: await this.api.page(this.context, start, signal) }
    })
  clearRecord = () => {
    if (!this.state.busy) this.update({ record: null, error: null })
  }
  inspect = (identifier: string) =>
    this.run(async (signal) => ({
      record: await this.api.record(this.context, identifier, signal),
    }))
}
