import { maintenanceRequestsApi } from '../../api/maintenance-requests.ts'
import type {
  MaintenanceRequestFamily,
  MaintenanceRequestRecord,
  MaintenanceRequestPage,
} from '../../api/maintenance-requests.ts'
interface State {
  page: MaintenanceRequestPage | null
  record: MaintenanceRequestRecord | null
  busy: boolean
  error: string | null
}
const empty = (): State => ({ page: null, record: null, busy: false, error: null })
export class MaintenanceRequestsController {
  private context: string
  private family: MaintenanceRequestFamily
  private api: typeof maintenanceRequestsApi
  private state = empty()
  private listeners = new Set<() => void>()
  private pending: AbortController | null = null
  private disposed = false
  constructor(context: string, family: MaintenanceRequestFamily, api = maintenanceRequestsApi) {
    this.context = context
    this.family = family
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
    const request = new AbortController()
    this.pending = request
    this.update({ busy: true, error: null })
    try {
      const result = await action(request.signal)
      if (!this.disposed && !request.signal.aborted) this.update({ ...result, busy: false })
    } catch {
      if (!this.disposed && !request.signal.aborted)
        this.update({
          busy: false,
          error: 'The maintenance request is unavailable. Keep earlier outcomes unknown.',
        })
    } finally {
      request.abort()
      if (this.pending === request) this.pending = null
    }
  }
  page = (start = 0) =>
    this.run(async (signal) => {
      this.update({ page: null })
      return { page: await this.api.page(this.context, this.family, start, signal) }
    })
  inspect = (identifier: string) =>
    this.run(async (signal) => {
      this.update({ record: null })
      return { record: await this.api.record(this.context, this.family, identifier, signal) }
    })
  clearRecord = () => {
    if (!this.state.busy) this.update({ record: null })
  }
}
