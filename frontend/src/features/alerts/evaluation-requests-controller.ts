import { alertRecordsApi } from '../../api/alert-records.ts'
import type { EvaluationRequest, EvaluationRequestPage } from '../../api/evaluation-requests.ts'

interface RequestState {
  page: EvaluationRequestPage | null
  record: EvaluationRequest | null
  busy: boolean
  error: string | null
}
const empty = (): RequestState => ({ page: null, record: null, busy: false, error: null })
type Api = Pick<typeof alertRecordsApi, 'requests' | 'request'>

export class EvaluationRequestsController {
  private state = empty()
  private listeners = new Set<() => void>()
  private pending: AbortController | null = null
  private disposed = false
  private context: string
  private api: Api
  constructor(context: string, api: Api = alertRecordsApi) {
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
  private update(patch: Partial<RequestState>) {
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
  private async run(action: (signal: AbortSignal) => Promise<Partial<RequestState>>) {
    if (this.disposed || this.state.busy) return
    const current = new AbortController()
    this.pending = current
    this.update({ busy: true, error: null })
    try {
      const result = await action(current.signal)
      if (!this.disposed && !current.signal.aborted) this.update({ ...result, busy: false })
    } catch (error) {
      if (!this.disposed && !current.signal.aborted)
        this.update({
          busy: false,
          error: error instanceof Error ? error.message : 'The recorded request is unavailable.',
        })
    } finally {
      current.abort()
      if (this.pending === current) this.pending = null
    }
  }
  page = (start = 0) =>
    this.run(async (signal) => {
      this.update({ page: null })
      return { page: await this.api.requests(this.context, start, signal) }
    })
  inspect = (identifier: string) =>
    this.run(async (signal) => {
      this.update({ record: null })
      return { record: await this.api.request(this.context, identifier, signal) }
    })
  clearRecord = () => {
    if (!this.state.busy) this.update({ record: null })
  }
}
