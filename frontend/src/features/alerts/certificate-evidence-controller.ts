import { ConsoleReadError } from '../../api/session-read.ts'
import { certificateEvidenceApi } from '../../api/certificate-evidence.ts'
import type { CertificatePage } from '../../api/certificate-evidence.ts'
interface State {
  page: CertificatePage | null
  busy: boolean
  error: string | null
}
export class CertificateEvidenceController {
  private context: string
  private api: typeof certificateEvidenceApi
  private state: State = { page: null, busy: false, error: null }
  private listeners = new Set<() => void>()
  private pending: AbortController | null = null
  private disposed = false
  constructor(context: string, api = certificateEvidenceApi) {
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
    this.update({ page: null, busy: false, error: null })
  }
  clear = () => {
    if (!this.state.busy) this.update({ page: null, error: null })
  }
  read = async (identifier: string, start = 0) => {
    if (this.disposed || this.state.busy) return
    const pending = new AbortController()
    this.pending = pending
    this.update({ page: null, busy: true, error: null })
    try {
      const page = await this.api.read(this.context, identifier, start, pending.signal)
      if (!this.disposed && !pending.signal.aborted) this.update({ page, busy: false })
    } catch (error) {
      if (!this.disposed && !pending.signal.aborted)
        this.update({
          busy: false,
          error:
            error instanceof ConsoleReadError
              ? error.message
              : 'Saved certificate evidence is unavailable. Current state remains unknown.',
        })
    } finally {
      pending.abort()
      if (this.pending === pending) this.pending = null
    }
  }
}
