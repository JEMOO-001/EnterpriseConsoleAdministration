import {
  dataValidationApi,
  validActionId,
  validRequest,
  type DataValidationOptions,
  type DataValidationPreview,
  type DataValidationRequest,
  type DataValidationResponse,
  type DataValidationStatus,
} from '../../api/data-validation.ts'

export type DataValidationBusy = 'preview' | 'apply' | 'status'

export interface DataValidationSnapshot {
  readonly busy: DataValidationBusy | null
  readonly error: Error | null
  readonly loading: boolean
  readonly loadError: Error | null
  readonly options: DataValidationOptions | null
  readonly history: readonly DataValidationStatus[] | null
  readonly preview: DataValidationResponse<DataValidationPreview> | null
  readonly status: DataValidationResponse<DataValidationStatus> | null
  readonly actionId: string
  readonly applyAttempted: boolean
}

export type DataValidationClient = Pick<
  typeof dataValidationApi,
  'options' | 'history' | 'status' | 'preview' | 'apply'
>

export const emptyDataValidationSnapshot: DataValidationSnapshot = Object.freeze({
  busy: null,
  error: null,
  loading: false,
  loadError: null,
  options: null,
  history: null,
  preview: null,
  status: null,
  actionId: '',
  applyAttempted: false,
})

interface Pending {
  abort: AbortController
  revision: number
}

const failure = (error: unknown) =>
  error instanceof Error
    ? error
    : new Error('The validation request did not finish. Read its saved status before continuing.')

/** One signed-in account. Saved reads never recreate consent for a native request. */
export class DataValidationController {
  readonly context: string
  private onAction: (id: string) => void
  private readonly api: DataValidationClient
  private readonly now: () => number
  private snapshot: DataValidationSnapshot = emptyDataValidationSnapshot
  private readonly listeners = new Set<() => void>()
  private pending: Pending | null = null
  private loading: { promise: Promise<void>; abort: AbortController } | null = null
  // The latest saved reference requested while an apply is in flight; opened when it ends.
  private deferred: string | null = null
  private revision = 0
  private disposed = false

  constructor(
    context: string,
    onAction: (id: string) => void,
    dependencies: { api?: DataValidationClient; now?: () => number } = {},
  ) {
    this.context = context
    this.onAction = onAction
    this.api = dependencies.api ?? dataValidationApi
    this.now = dependencies.now ?? Date.now
  }

  readonly getSnapshot = (): DataValidationSnapshot => this.snapshot

  readonly subscribe = (listener: () => void): (() => void) => {
    if (this.disposed) return () => undefined
    this.listeners.add(listener)
    return () => this.listeners.delete(listener)
  }

  updateCallback(onAction: (id: string) => void) {
    this.onAction = onAction
  }

  private publish(patch: Partial<DataValidationSnapshot>) {
    if (this.disposed) return
    this.snapshot = Object.freeze({ ...this.snapshot, ...patch })
    for (const listener of this.listeners) listener()
  }

  private abortPending() {
    this.revision++
    this.pending?.abort.abort()
    this.pending = null
  }

  private begin(kind: DataValidationBusy, patch: Partial<DataValidationSnapshot> = {}) {
    if (
      this.disposed ||
      !this.context ||
      this.snapshot.busy ||
      (this.snapshot.loading && kind !== 'status')
    )
      return null
    const pending = { abort: new AbortController(), revision: ++this.revision }
    this.pending = pending
    this.publish({ ...patch, busy: kind, error: null })
    return pending
  }

  private current(pending: Pending) {
    return !this.disposed && this.pending === pending && !pending.abort.signal.aborted
  }

  private async run<T>(
    pending: Pending,
    send: (signal: AbortSignal) => Promise<T>,
    success: (result: T) => Partial<DataValidationSnapshot>,
    selected?: (result: T) => void,
  ) {
    try {
      const result = await send(pending.abort.signal)
      if (!this.current(pending)) return
      const patch = success(result)
      this.pending = null
      this.publish({ ...patch, busy: null, error: null })
      if (!this.disposed && pending.revision === this.revision) selected?.(result)
    } catch (error) {
      if (!this.current(pending)) return
      this.pending = null
      this.publish({ busy: null, error: failure(error) })
    }
  }

  private matching(result: DataValidationResponse<{ id: string }>, id?: string) {
    if (
      !result?.data ||
      !validActionId(result.data.id) ||
      (id !== undefined && result.data.id !== id)
    )
      throw new Error(
        'The Console returned a different validation. Read the selected saved status.',
      )
  }

  /**
   * Configuration and private saved history only; never a native request. Concurrent callers
   * share one in-flight load, which action requests and saved-status navigation never abort.
   */
  readonly load = (): Promise<void> => {
    if (this.disposed) return Promise.resolve()
    if (this.loading) return this.loading.promise
    const pendingPreview = this.snapshot.busy === 'preview'
    if (pendingPreview) this.abortPending()
    const abort = new AbortController()
    // A refresh requires new consent even when configuration ultimately stays equal.
    // In-flight applies retain their uncertainty; saved-status reads can finish normally.
    this.publish({
      loading: true,
      loadError: null,
      preview: null,
      ...(pendingPreview ? { busy: null } : {}),
    })
    const promise = (async () => {
      try {
        const options = await this.api.options(abort.signal)
        const history = await this.api.history(abort.signal)
        if (this.disposed || abort.signal.aborted) return
        this.publish({
          options: options.data,
          history: history.data,
        })
      } catch (error) {
        if (!this.disposed && !abort.signal.aborted) this.publish({ loadError: failure(error) })
      } finally {
        if (this.loading?.abort === abort) {
          this.loading = null
          this.publish({ loading: false })
        }
      }
    })()
    this.loading = { promise, abort }
    return promise
  }

  readonly open = async (id: string) => {
    if (this.disposed || typeof id !== 'string') return
    if (this.snapshot.busy === 'apply') {
      // Navigation never aborts an apply or clears its consumed consent and uncertainty. Only
      // the latest request is kept; returning to the current reference cancels an older one.
      this.deferred = id
      return
    }
    if (id === this.snapshot.actionId) return
    this.abortPending()
    this.snapshot = Object.freeze({
      ...emptyDataValidationSnapshot,
      loading: this.snapshot.loading,
      loadError: this.snapshot.loadError,
      options: this.snapshot.options,
      history: this.snapshot.history,
    })
    if (!id) {
      this.publish({})
      return
    }
    if (!validActionId(id)) {
      this.publish({ error: new Error('The saved validation reference is invalid.') })
      return
    }
    this.publish({ actionId: id })
    await this.refresh()
  }

  /** A changed operation or target drops stale work, the old preview and its consent at once. */
  readonly retarget = () => {
    if (this.disposed || this.snapshot.busy === 'apply') return
    const preview = this.snapshot.preview
    if (this.snapshot.busy) this.abortPending()
    this.publish({ busy: null, preview: null, applyAttempted: false, error: null })
    if (preview && this.snapshot.actionId === preview.data.id) {
      this.publish({ actionId: '' })
      this.onAction('')
    }
  }

  readonly preview = async (request: DataValidationRequest) => {
    if (!validRequest(request)) {
      this.publish({ error: new Error('Choose a granted configured validation target.') })
      return
    }
    const pending = this.begin('preview', { preview: null, status: null, applyAttempted: false })
    if (!pending) return
    await this.run(
      pending,
      (signal) => this.api.preview(this.context, request, signal),
      (result) => {
        this.matching(result)
        return { preview: result, actionId: result.data.id }
      },
      (result) => this.onAction(result.data.id),
    )
  }

  readonly apply = async () => {
    const preview = this.snapshot.preview
    if (this.disposed || this.snapshot.busy || this.snapshot.applyAttempted) return
    if (!preview || preview.data.id !== this.snapshot.actionId) {
      this.publish({ error: new Error('Review a new preview before requesting validation.') })
      return
    }
    const expiry = Date.parse(preview.data.expires_at)
    if (!Number.isFinite(expiry) || this.now() >= expiry) {
      this.publish({ preview: null, error: new Error('This preview expired. Read a new preview.') })
      return
    }
    // Consent is consumed synchronously, before any await; no error ever restores it.
    const pending = this.begin('apply', { preview: null, status: null, applyAttempted: true })
    if (!pending) return
    await this.run(
      pending,
      (signal) => this.api.apply(this.context, preview.data, signal),
      (result) => {
        const data = result?.data
        this.matching(result, preview.data.id)
        if (
          data.operation !== preview.data.operation ||
          data.source !== preview.data.source ||
          data.selector !== preview.data.selector ||
          data.kind !== preview.data.kind
        )
          throw new Error(
            'The Console returned a different validation. Read the selected saved status.',
          )
        return { status: result }
      },
    )
    const deferred = this.deferred
    this.deferred = null
    if (deferred !== null) await this.open(deferred)
    // A new saved run becomes discoverable without a reload; this reads private history only.
    // A load issued before the claim may not know the new run, so a fresh one always follows.
    const earlier = this.loading
    if (earlier) await earlier.promise
    if (!this.disposed) await this.load()
  }

  readonly refresh = async () => {
    const id = this.snapshot.actionId
    if (!validActionId(id)) return
    // Reading saved status always drops an open preview and its consent.
    const pending = this.begin('status', { status: null, preview: null })
    if (!pending) return
    await this.run(
      pending,
      (signal) => this.api.status(id, signal),
      (result) => {
        this.matching(result, id)
        return { status: result }
      },
    )
  }

  dispose() {
    this.disposed = true
    this.deferred = null
    this.abortPending()
    this.loading?.abort.abort()
    this.loading = null
    this.snapshot = emptyDataValidationSnapshot
    this.listeners.clear()
  }

  /** Lifecycle setup reconnects this account scope with no prior consent. */
  activate() {
    if (!this.disposed) return
    this.disposed = false
    this.deferred = null
    this.snapshot = emptyDataValidationSnapshot
  }
}
