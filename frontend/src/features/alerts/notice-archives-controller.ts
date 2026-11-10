import { noticeArchivesApi } from '../../api/notice-archives.ts'
import type { NoticeArchivesApi } from '../../api/notice-archives.ts'
import {
  archiveMatches,
  checkedArchive,
  archiveAttempt,
  archivePreview,
} from '../../api/notice-archive-contract.ts'
import type {
  ArchiveState,
  CandidatePage,
  ArchivePage,
  NoticeArchivePreview,
  NoticeArchiveAttempt,
  NoticeFamily,
  NoticeView,
  SavedNotice,
} from '../../api/notice-archive-contract.ts'
import { refused } from '../../api/alert-contract-values.ts'

interface State {
  family: NoticeFamily
  status: ArchiveState | null
  page: CandidatePage | null
  selected: SavedNotice[]
  action: NoticeArchivePreview | null
  uncertain: boolean
  busy: boolean
  error: string | null
  history: ArchivePage<NoticeArchivePreview> | null
  requests: ArchivePage<NoticeArchiveAttempt> | null
  inspected: NoticeArchivePreview | NoticeArchiveAttempt | null
}
const empty = (family: NoticeFamily = 'job'): State => ({
  family,
  status: null,
  page: null,
  selected: [],
  action: null,
  uncertain: false,
  busy: false,
  error: null,
  history: null,
  requests: null,
  inspected: null,
})
export class NoticeArchivesController {
  private context: string
  private api: NoticeArchivesApi
  private state = empty()
  private listeners = new Set<() => void>()
  private pending: AbortController | null = null
  private disposed = false
  constructor(context: string, api: NoticeArchivesApi = noticeArchivesApi) {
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
  chooseFamily = (scope: NoticeFamily) => {
    if (this.disposed || this.state.busy || this.state.action || this.state.uncertain) return
    this.update(empty(scope))
  }
  private async run(work: (signal: AbortSignal) => Promise<Partial<State>>) {
    if (this.disposed || this.state.busy) return
    const pending = new AbortController()
    this.pending = pending
    this.update({ busy: true, error: null })
    try {
      const result = await work(pending.signal)
      if (!this.disposed && !pending.signal.aborted) this.update({ ...result, busy: false })
    } catch {
      if (!this.disposed && !pending.signal.aborted)
        this.update({
          busy: false,
          error:
            'The local archive request is unavailable. Keep uncertain outcomes unknown and inspect exact records.',
        })
    } finally {
      pending.abort()
      if (this.pending === pending) this.pending = null
    }
  }
  loadState = () => {
    if (this.state.busy || this.disposed) return
    if (this.state.action?.state === 'preview' && !this.state.uncertain)
      this.update({ action: null })
    this.update({ status: null, selected: [] })
    const scope = this.state.family
    return this.run(async (signal) => ({
      status: await this.api.state(this.context, scope, signal),
    }))
  }
  candidates = (selectedView: NoticeView = 'recent', start = 0) => {
    if (this.state.busy || this.disposed) return
    this.update({ page: null })
    const scope = this.state.family
    return this.run(async (signal) => ({
      page: await this.api.candidates(this.context, scope, selectedView, start, signal),
    }))
  }
  toggle = (record: SavedNotice) => {
    if (
      this.disposed ||
      this.state.busy ||
      this.state.action ||
      this.state.uncertain ||
      this.state.page?.view !== 'recent' ||
      !this.state.page.records.some((row) => row.id === record.id)
    )
      return
    if (this.state.selected.some((row) => row.id === record.id)) this.drop(record.id)
    else if (this.state.selected.length < 20)
      this.update({ selected: [...this.state.selected, record] })
  }
  drop = (identifier: string) => {
    if (!this.disposed && !this.state.busy && !this.state.action && !this.state.uncertain)
      this.update({ selected: this.state.selected.filter((row) => row.id !== identifier) })
  }
  preview = () => {
    const { family: scope, status, selected, action, uncertain } = this.state
    if (
      !status ||
      !selected.length ||
      action ||
      uncertain ||
      status.archived_count + selected.length > 1000
    )
      return
    return this.run(async (signal) => {
      const proposal = await this.api.preview(
        this.context,
        scope,
        status.archived_count,
        selected.map((row) => row.id),
        signal,
      )
      const { checked_at: _checked, ...before } = status
      if (
        JSON.stringify(proposal.before) !== JSON.stringify(before) ||
        JSON.stringify(proposal.records) !== JSON.stringify(selected)
      )
        throw refused()
      return { action: proposal }
    })
  }
  apply = (confirmed: boolean) => {
    const original = this.state.action
    if (
      confirmed !== true ||
      !original ||
      original.state !== 'preview' ||
      this.state.uncertain ||
      this.state.busy ||
      this.disposed
    )
      return
    this.update({ uncertain: true })
    return this.run(async (signal) => {
      const result = await this.api.apply(this.context, original.family, original.id, signal)
      if (!archiveMatches(result, original)) throw refused()
      return {
        action: { ...original, state: 'applied' as const, result },
        uncertain: false,
        status: null,
        page: null,
        selected: [],
      }
    })
  }
  private readOutcome(durable: boolean) {
    const original = this.state.action
    if (!original) return
    return this.run(async (signal) => {
      const result = checkedArchive(
        await (durable ? this.api.record : this.api.receipt)(
          this.context,
          original.family,
          original.id,
          signal,
        ),
        original,
      )
      return {
        action: result,
        uncertain: result.state === 'applied' ? false : this.state.uncertain,
      }
    })
  }
  receipt = () => this.readOutcome(false)
  recover = () => this.readOutcome(true)
  close = () => {
    if (!this.disposed && !this.state.busy && !this.state.uncertain)
      this.update({ action: null, status: null, page: null, selected: [] })
  }
  history = (start = 0) => {
    if (this.disposed || this.state.busy) return
    this.update({ history: null })
    return this.run(async (signal) => ({
      history: await this.api.history(this.context, this.state.family, start, signal),
    }))
  }
  requests = (start = 0) => {
    if (this.disposed || this.state.busy) return
    this.update({ requests: null })
    return this.run(async (signal) => ({
      requests: await this.api.requests(this.context, this.state.family, start, signal),
    }))
  }
  clearInspection = () => {
    if (!this.disposed && !this.state.busy) this.update({ inspected: null })
  }
  inspect = (identifier: string, kind: 'record' | 'request') => {
    if (this.disposed || this.state.busy) return
    this.update({ inspected: null })
    return this.run(async (signal) => ({
      inspected: await (kind === 'record' ? this.api.record : this.api.recordedRequest)(
        this.context,
        this.state.family,
        identifier,
        signal,
      ),
    }))
  }
  restore = (value: NoticeArchivePreview | NoticeArchiveAttempt) => {
    if (this.disposed || this.state.busy) return
    try {
      const incoming =
        'proposal' in value
          ? archiveAttempt(value, this.state.family)
          : archivePreview(value, this.state.family)
      const next = 'proposal' in incoming ? (incoming.outcome ?? incoming.proposal) : incoming
      if (!('proposal' in incoming) && next.state !== 'applied') throw refused()
      const current = this.state.action
      if (current) {
        if (current.id !== next.id) throw refused()
        checkedArchive(next, current)
      }
      this.update({
        action: next,
        uncertain: next.state !== 'applied',
        status: null,
        page: null,
        selected: [],
        error: null,
      })
    } catch {
      this.update({
        error:
          'Keep the current request unchanged. The selected archive reference cannot replace it.',
      })
    }
  }
}
