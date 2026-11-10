import {
  logDebugApi,
  type LogDebugPreview,
  type LogDebugResponse,
  type LogDebugStatus,
} from '../../api/log-debug.ts'

export type LogDebugBusy = 'preview' | 'apply' | 'status' | 'recheck'

export interface LogDebugSnapshot {
  readonly busy: LogDebugBusy | null
  readonly error: Error | null
  readonly preview: LogDebugResponse<LogDebugPreview> | null
  readonly status: LogDebugResponse<LogDebugStatus> | null
  readonly statusKind: 'saved' | 'fresh' | null
  readonly actionId: string
  readonly applyAttempted: boolean
}

export type LogDebugClient = Pick<typeof logDebugApi, 'preview' | 'apply' | 'status' | 'recheck'>

interface Dependencies {
  api?: LogDebugClient
  now?: () => number
  readOnly?: boolean
}

export const emptyLogDebugSnapshot: LogDebugSnapshot = Object.freeze({
  busy: null,
  error: null,
  preview: null,
  status: null,
  statusKind: null,
  actionId: '',
  applyAttempted: false,
})

interface Request {
  abort: AbortController
  revision: number
}

const validId = (id: string) => /^[a-f0-9]{32}$/.test(id)
const failure = (error: unknown) =>
  error instanceof Error
    ? error
    : new Error(
        'The logging request did not finish. Read its saved status before taking another action.',
      )

/** One account/source selection. Saved reads never recreate an applicable preview. */
export class LogDebugController {
  readonly context: string
  readonly source: string
  readonly readOnly: boolean
  private onAction: (id: string) => void
  private readonly api: LogDebugClient
  private readonly now: () => number
  private snapshot: LogDebugSnapshot = emptyLogDebugSnapshot
  private readonly listeners = new Set<() => void>()
  private request: Request | null = null
  private revision = 0
  private disposed = false

  constructor(
    context: string,
    source: string,
    onAction: (id: string) => void,
    dependencies: Dependencies = {},
  ) {
    this.context = context
    this.source = source
    this.readOnly = dependencies.readOnly ?? false
    this.onAction = onAction
    this.api = dependencies.api ?? logDebugApi
    this.now = dependencies.now ?? Date.now
  }

  readonly getSnapshot = (): LogDebugSnapshot => this.snapshot

  updateCallback(onAction: (id: string) => void) {
    this.onAction = onAction
  }

  readonly subscribe = (listener: () => void): (() => void) => {
    if (this.disposed) return () => undefined
    this.listeners.add(listener)
    return () => this.listeners.delete(listener)
  }

  private publish(patch: Partial<LogDebugSnapshot>) {
    if (this.disposed) return
    this.snapshot = Object.freeze({ ...this.snapshot, ...patch })
    for (const listener of this.listeners) listener()
  }

  private scopeReady() {
    if (this.disposed) return false
    if (!this.context || !/^(Portal|[a-z][a-z0-9_-]{0,47})$/.test(this.source)) {
      this.publish({ error: new Error('Sign in and choose a configured logging source.') })
      return false
    }
    return true
  }

  private mutationAllowed() {
    if (this.disposed) return false
    if (!this.readOnly) return true
    this.publish({
      error: new Error(
        'This recorded source is no longer in your current granted sources. Only saved status can be read.',
      ),
    })
    return false
  }

  private abortRequest() {
    this.revision++
    this.request?.abort.abort()
    this.request = null
  }

  private begin(kind: LogDebugBusy, patch: Partial<LogDebugSnapshot> = {}): Request | null {
    if (!this.scopeReady() || this.snapshot.busy) return null
    const request = { abort: new AbortController(), revision: ++this.revision }
    this.request = request
    this.publish({ ...patch, busy: kind, error: null })
    return request
  }

  private current(request: Request) {
    return !this.disposed && this.request === request && !request.abort.signal.aborted
  }

  private async run<T>(
    request: Request,
    send: (signal: AbortSignal) => Promise<T>,
    success: (result: T) => Partial<LogDebugSnapshot>,
    selected?: (result: T) => void,
  ): Promise<void> {
    try {
      const result = await send(request.abort.signal)
      if (!this.current(request)) return
      const patch = success(result)
      this.request = null
      this.publish({ ...patch, busy: null, error: null })
      if (!this.disposed && request.revision === this.revision) selected?.(result)
    } catch (error) {
      if (!this.current(request)) return
      this.request = null
      this.publish({ busy: null, error: failure(error) })
    }
  }

  private matching(result: LogDebugResponse<LogDebugPreview | LogDebugStatus>, id?: string) {
    if (
      !result?.data ||
      result.data.source !== this.source ||
      !validId(result.data.id) ||
      (id !== undefined && result.data.id !== id)
    ) {
      throw new Error(
        'The Console returned a different logging action. Read the selected saved status.',
      )
    }
  }

  readonly open = async (id: string): Promise<void> => {
    if (this.disposed || id === this.snapshot.actionId) return
    this.abortRequest()
    this.snapshot = emptyLogDebugSnapshot
    if (!id) {
      this.publish({})
      return
    }
    if (!validId(id)) {
      this.publish({ error: new Error('The saved logging action reference is invalid.') })
      return
    }
    this.publish({ actionId: id })
    await this.refresh()
  }

  readonly preview = async (): Promise<void> => {
    if (!this.mutationAllowed()) return
    const request = this.begin('preview', { preview: null, status: null, statusKind: null })
    if (!request) return
    await this.run(
      request,
      (signal) => this.api.preview(this.context, this.source, signal),
      (result) => {
        this.matching(result)
        return { preview: result, actionId: result.data.id, applyAttempted: false }
      },
      (result) => this.onAction(result.data.id),
    )
  }

  readonly apply = async (): Promise<void> => {
    if (!this.mutationAllowed()) return
    if (this.disposed || this.snapshot.busy || this.snapshot.applyAttempted) return
    const preview = this.snapshot.preview
    if (
      !preview ||
      preview.data.id !== this.snapshot.actionId ||
      preview.data.source !== this.source
    ) {
      this.publish({
        error: new Error('Read and review a new preview before applying a logging change.'),
      })
      return
    }
    const expiry = Date.parse(preview.data.expires_at)
    if (!Number.isFinite(expiry) || this.now() >= expiry) {
      this.publish({
        preview: null,
        error: new Error('This logging preview expired. Read a new preview.'),
      })
      return
    }
    const id = preview.data.id
    // Consume synchronously before any asynchronous work; ambiguous errors never permit replay.
    const request = this.begin('apply', {
      preview: null,
      status: null,
      statusKind: null,
      applyAttempted: true,
    })
    if (!request) return
    await this.run(
      request,
      (signal) => this.api.apply(this.context, id, this.source, signal),
      (result) => {
        this.matching(result, id)
        return { status: result, statusKind: 'fresh' }
      },
    )
  }

  readonly refresh = async (): Promise<void> => {
    const id = this.snapshot.actionId
    if (!validId(id)) return
    const request = this.begin('status', { status: null, statusKind: null })
    if (!request) return
    await this.run(
      request,
      (signal) => this.api.status(id, this.source, signal),
      (result) => {
        this.matching(result, id)
        return { status: result, statusKind: 'saved' }
      },
    )
  }

  readonly recheck = async (): Promise<void> => {
    if (!this.mutationAllowed()) return
    const id = this.snapshot.actionId
    if (!validId(id)) return
    const request = this.begin('recheck', { status: null, statusKind: null })
    if (!request) return
    await this.run(
      request,
      (signal) => this.api.recheck(this.context, id, this.source, signal),
      (result) => {
        this.matching(result, id)
        return { status: result, statusKind: 'fresh' }
      },
    )
  }

  dispose() {
    this.disposed = true
    this.abortRequest()
    this.snapshot = emptyLogDebugSnapshot
    this.listeners.clear()
  }

  /** Lifecycle setup reconnects this scope with no prior review consent. */
  activate() {
    if (!this.disposed) return
    this.disposed = false
    this.snapshot = emptyLogDebugSnapshot
  }
}
