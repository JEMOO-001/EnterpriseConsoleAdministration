import {
  LOOKUP_PAGE,
  reverseReferencesApi,
  UrlInputRefused,
  UrlSelectionChanged,
  validReferenceUrl,
} from '../../api/reverse-references.ts'
import type {
  ReverseBatchOutcome,
  ReverseIndexStatus,
  ReverseReferenceReport,
  UrlReferenceReport,
} from '../../api/reverse-reference-types'
import { ConsoleReadError } from '../../api/session-read.ts'

export type IndexAction = 'start' | 'continue' | 'rebuild' | 'delete'
export type ReverseBusy = 'status' | 'change' | 'lookup' | 'url'
export type ReverseIndexOutcome = ReverseBatchOutcome | 'refreshed'

export interface ReverseReferencesSnapshot {
  readonly status: ReverseIndexStatus | null
  readonly statusError: Error | null
  readonly busy: ReverseBusy | null
  /** A change failed or was refused: controls stay locked until a fresh status read succeeds. */
  readonly needsStatus: boolean
  /** The failed change may have been committed before its response was lost. */
  readonly uncertain: boolean
  /** A lookup answered for another index state; it was withheld and status must be read again. */
  readonly stale: boolean
  readonly error: Error | null
  readonly outcome: ReverseIndexOutcome | null
  /** Only ever a lookup of the current item, run and revision that was explicitly requested. */
  readonly report: ReverseReferenceReport | null
  readonly urlReport: UrlReferenceReport | null
  /**
   * An ordinary URL-check failure for the address it was sent for; shown beside the URL form.
   * `inputInvalid` is true only when the address itself was refused (locally, or by a server 422);
   * availability, authentication, network and time-budget failures leave it false.
   */
  readonly urlError: {
    readonly url: string
    readonly error: Error
    readonly inputInvalid: boolean
  } | null
}

export type ReverseReferencesClient = Pick<
  typeof reverseReferencesApi,
  'status' | 'start' | 'batch' | 'refresh' | 'rebuild' | 'remove' | 'lookup' | 'lookupUrl'
>

export const emptyReverseSnapshot: ReverseReferencesSnapshot = Object.freeze({
  status: null,
  statusError: null,
  busy: null,
  needsStatus: false,
  uncertain: false,
  stale: false,
  error: null,
  outcome: null,
  report: null,
  urlReport: null,
  urlError: null,
})

/** HTTP refusals the server returns before any write; anything else may have committed. */
function knownRefusal(error: unknown) {
  return error instanceof ConsoleReadError && [403, 409, 422].includes(error.status)
}

const failure = (error: unknown) =>
  error instanceof Error ? error : new Error('The request did not finish. Check the index status.')

/** One verified account and one selected item. Every native read is an explicit action. */
export class ReverseReferencesController {
  readonly context: string
  readonly itemId: string
  private readonly api: ReverseReferencesClient
  private snapshot: ReverseReferencesSnapshot = emptyReverseSnapshot
  private readonly listeners = new Set<() => void>()
  private pending: AbortController | null = null
  private disposed = false

  constructor(
    context: string,
    itemId: string,
    dependencies: { api?: ReverseReferencesClient } = {},
  ) {
    this.context = context
    this.itemId = itemId
    this.api = dependencies.api ?? reverseReferencesApi
  }

  readonly getSnapshot = (): ReverseReferencesSnapshot => this.snapshot

  readonly subscribe = (listener: () => void): (() => void) => {
    if (this.disposed) return () => undefined
    this.listeners.add(listener)
    return () => this.listeners.delete(listener)
  }

  private publish(patch: Partial<ReverseReferencesSnapshot>) {
    if (this.disposed) return
    this.snapshot = Object.freeze({ ...this.snapshot, ...patch })
    for (const listener of this.listeners) listener()
  }

  private begin(busy: ReverseBusy, patch: Partial<ReverseReferencesSnapshot>) {
    const pending = new AbortController()
    this.pending = pending
    this.publish({ ...patch, busy })
    return pending
  }

  private current(pending: AbortController) {
    return !this.disposed && this.pending === pending && !pending.signal.aborted
  }

  /** Whether an index change may be sent now. */
  canChange() {
    const { busy, needsStatus, status } = this.snapshot
    return !this.disposed && Boolean(this.context) && !busy && !needsStatus && status !== null
  }

  /** Saved status only; never a Portal request. A pending lookup is withdrawn, never a change. */
  readonly load = async () => {
    if (this.disposed || !this.context || this.snapshot.busy === 'change') return
    if (this.snapshot.busy === 'status') return
    this.pending?.abort()
    const pending = this.begin('status', {
      report: null,
      urlReport: null,
      urlError: null,
      statusError: null,
    })
    try {
      const status = await this.api.status(pending.signal)
      if (!this.current(pending)) return
      this.pending = null
      // Only a fresh verified status reconciles an uncertain or refused change.
      this.publish({
        status,
        busy: null,
        needsStatus: false,
        uncertain: false,
        stale: false,
        error: null,
        outcome: null,
      })
    } catch (error) {
      if (!this.current(pending)) return
      this.pending = null
      // A failed read never unlocks the old run and revision.
      this.publish({ busy: null, statusError: failure(error) })
    }
  }

  readonly act = async (action: IndexAction) => {
    if (!this.canChange()) return
    const status = this.snapshot.status as ReverseIndexStatus
    const run = status.run
    if ((action === 'start') !== (run === null)) return
    const pending = this.begin('change', {
      report: null,
      urlReport: null,
      urlError: null,
      error: null,
      outcome: null,
    })
    try {
      const { next, outcome } = await this.send(action, status, pending.signal)
      if (!this.current(pending)) return
      this.pending = null
      this.publish({ status: next, busy: null, outcome })
    } catch (error) {
      if (!this.current(pending)) return
      this.pending = null
      this.changeFailed(error)
    }
  }

  private changeFailed(error: unknown) {
    const known = knownRefusal(error)
    this.publish({
      busy: null,
      needsStatus: true,
      uncertain: !known,
      stale: false,
      error: known ? failure(error) : null,
    })
  }

  /** Refresh only one known source; its result is never automatically looked up again. */
  readonly refresh = async (sourceId: string) => {
    const status = this.snapshot.status
    const run = status?.run
    if (
      !this.canChange() ||
      !status ||
      !run ||
      run.status === 'blocked' ||
      typeof sourceId !== 'string' ||
      !/^[a-f0-9]{32}$/.test(sourceId)
    )
      return
    const pending = this.begin('change', {
      report: null,
      urlReport: null,
      urlError: null,
      error: null,
      outcome: null,
    })
    try {
      const result = await this.api.refresh(this.context, run, sourceId, pending.signal)
      if (!this.current(pending)) return
      this.pending = null
      this.publish({
        status: { ...status, run: result.run, checked_at: result.checked_at },
        busy: null,
        outcome: 'refreshed',
      })
    } catch (error) {
      if (!this.current(pending)) return
      this.pending = null
      this.changeFailed(error)
    }
  }

  private async send(
    action: IndexAction,
    status: ReverseIndexStatus,
    signal: AbortSignal,
  ): Promise<{ next: ReverseIndexStatus; outcome: ReverseBatchOutcome | null }> {
    const run = status.run
    if (action === 'start')
      return { next: await this.api.start(this.context, signal), outcome: null }
    if (!run) throw new Error('Check the index status before continuing.')
    if (action === 'continue') {
      const result = await this.api.batch(this.context, run, signal)
      return {
        next: { ...status, run: result.run, checked_at: result.checked_at },
        outcome: result.outcome,
      }
    }
    const next =
      action === 'rebuild'
        ? await this.api.rebuild(this.context, run, signal)
        : await this.api.remove(this.context, run, signal)
    return { next, outcome: null }
  }

  /** One explicit lookup page, bound to the current run and revision at request time. */
  readonly lookup = async (start: number) => {
    const run = this.snapshot.status?.run
    if (
      !this.canChange() ||
      !run ||
      !Number.isSafeInteger(start) ||
      start < 0 ||
      start % LOOKUP_PAGE
    )
      return
    const bound = { run_id: run.run_id, revision: run.revision }
    const pending = this.begin('lookup', {
      report: null,
      urlReport: null,
      urlError: null,
      error: null,
    })
    try {
      const report = await this.api.lookup(this.itemId, start, pending.signal)
      if (!this.current(pending)) return
      this.pending = null
      const now = this.snapshot.status?.run
      if (
        report.run_id !== bound.run_id ||
        report.index?.revision !== bound.revision ||
        now?.run_id !== bound.run_id ||
        now.revision !== bound.revision
      ) {
        // The lookup read a different index state than the one clicked. Withhold it, and require a
        // fresh storage-only status before another explicit lookup; nothing is read again here.
        this.publish({
          busy: null,
          needsStatus: true,
          uncertain: false,
          stale: true,
          error: new Error(
            'Your index changed since its status was read. Check status, then look up again.',
          ),
        })
        return
      }
      this.publish({ busy: null, report })
    } catch (error) {
      if (!this.current(pending)) return
      this.pending = null
      this.publish({ busy: null, error: failure(error) })
    }
  }

  /**
   * Editing the address withdraws its report and its ordinary error. It never clears the shared
   * stale/uncertain status lock, so an edit cannot unlock controls or bypass a status read.
   */
  readonly clearUrlReport = () => {
    if (!this.snapshot.busy) this.publish({ urlReport: null, urlError: null })
  }

  /** One fresh URL comparison page; a failed read never becomes a pending mutation. */
  readonly lookupUrl = async (url: string, start: number) => {
    const run = this.snapshot.status?.run
    if (
      !this.canChange() ||
      !run ||
      !validReferenceUrl(url) ||
      !Number.isSafeInteger(start) ||
      start < 0 ||
      start > 20000 ||
      start % LOOKUP_PAGE
    )
      return
    const pending = this.begin('url', {
      report: null,
      urlReport: null,
      urlError: null,
      error: null,
    })
    try {
      const report = await this.api.lookupUrl(this.context, run, url, start, pending.signal)
      if (!this.current(pending)) return
      this.pending = null
      const now = this.snapshot.status?.run
      if (
        report.target_url !== url ||
        report.start !== start ||
        report.index.run_id !== run.run_id ||
        report.index.revision !== run.revision ||
        now?.run_id !== run.run_id ||
        now.revision !== run.revision
      ) {
        this.urlStale()
        return
      }
      this.publish({ busy: null, urlReport: report })
    } catch (error) {
      if (!this.current(pending)) return
      this.pending = null
      if (
        error instanceof UrlSelectionChanged ||
        (error instanceof ConsoleReadError && error.status === 409)
      )
        this.urlStale()
      // An ordinary read failure belongs to this address's form, not the item-ID error area.
      else
        this.publish({
          busy: null,
          urlError: {
            url,
            error: failure(error),
            inputInvalid:
              error instanceof UrlInputRefused ||
              (error instanceof ConsoleReadError && error.status === 422),
          },
        })
    }
  }

  private urlStale() {
    this.publish({
      busy: null,
      needsStatus: true,
      stale: true,
      uncertain: false,
      error: new Error('Your index changed. Check its saved status before another URL check.'),
    })
  }

  dispose() {
    this.disposed = true
    this.pending?.abort()
    this.pending = null
    this.snapshot = emptyReverseSnapshot
    this.listeners.clear()
  }

  /** Lifecycle setup reconnects this scope with no prior evidence or uncertainty. */
  activate() {
    if (!this.disposed) return
    this.disposed = false
    this.snapshot = emptyReverseSnapshot
  }
}
