import { jobFailuresApi, parseJobFailuresPage } from '../../api/job-failures.ts'
import type { JobFailurePage } from '../../api/job-failures.ts'

interface FailureState {
  page: JobFailurePage | null
  busy: boolean
  error: string | null
}
const empty = (): FailureState => ({ page: null, busy: false, error: null })

export class JobFailuresController {
  private state = empty()
  private request: AbortController | null = null
  private disposed = false
  private listeners = new Set<() => void>()
  private context: string
  private api: typeof jobFailuresApi
  constructor(context: string, api = jobFailuresApi) {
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
  private update(patch: Partial<FailureState>) {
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
  page = async (start = 0) => {
    if (this.disposed || this.state.busy) return
    const request = new AbortController()
    this.request = request
    this.update({ page: null, busy: true, error: null })
    try {
      const page = parseJobFailuresPage(
        await this.api.page(this.context, start, request.signal),
        start,
      )
      if (!this.disposed && !request.signal.aborted) this.update({ page, busy: false })
    } catch (error) {
      if (!this.disposed && !request.signal.aborted)
        this.update({
          busy: false,
          error: error instanceof Error ? error.message : 'Saved job failures are unavailable.',
        })
    } finally {
      request.abort()
      if (this.request === request) this.request = null
    }
  }
}
