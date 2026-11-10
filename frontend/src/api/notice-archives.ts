import { authApi } from './auth.ts'
import { readPrivateAlert, changePrivateAlert } from './alerts.ts'
import { ConsoleReadError } from './session-read.ts'
import { id, integer, refused } from './alert-contract-values.ts'
import {
  family,
  view,
  archiveState,
  candidatePage,
  archivePreview,
  archiveResult,
  archiveHistory,
  archiveAttempt,
  archiveRequests,
} from './notice-archive-contract.ts'
import type { NoticeFamily, NoticeView } from './notice-archive-contract.ts'

const base = '/api/alerts/notice-archives/'
const fallback =
  'The local notice archive request is unavailable. Keep uncertain outcomes unknown and inspect exact records.'
class ArchiveContextChanged extends Error {
  constructor() {
    super('The signed-in account changed. Read notice archive records again.')
  }
}
async function request(context: string, path: string, signal: AbortSignal, body?: object) {
  const verify = async () => {
    signal.throwIfAborted()
    const state = await authApi.session(signal)
    signal.throwIfAborted()
    if (state.state !== 'authenticated' || state.context_id !== context)
      throw new ArchiveContextChanged()
  }
  try {
    await verify()
    const result =
      body === undefined
        ? await readPrivateAlert<unknown>(path, signal, fallback)
        : await changePrivateAlert<unknown>(context, path, body, signal, fallback)
    await verify()
    return result
  } catch (error) {
    signal.throwIfAborted()
    if (error instanceof ArchiveContextChanged) throw error
    if (error instanceof ConsoleReadError) throw new ConsoleReadError(error.status, fallback)
    throw new Error(fallback)
  }
}
function position(start: number, max: number) {
  integer(start, 0, max)
  if (start % 20) throw refused()
}
function path(scope: NoticeFamily) {
  return base + family(scope)
}
export const noticeArchivesApi = {
  state: async (context: string, scope: NoticeFamily, signal: AbortSignal) =>
    archiveState(await request(context, path(scope) + '/state', signal), scope),
  candidates: async (
    context: string,
    scope: NoticeFamily,
    selectedView: NoticeView,
    start: number,
    signal: AbortSignal,
  ) => {
    position(start, 980)
    return candidatePage(
      await request(
        context,
        path(scope) + '/candidates?view=' + view(selectedView) + '&start=' + start,
        signal,
      ),
      scope,
      selectedView,
      start,
    )
  },
  preview: async (
    context: string,
    scope: NoticeFamily,
    revision: number,
    ids: string[],
    signal: AbortSignal,
  ) => {
    integer(revision, 0, 1000)
    if (!ids.length || ids.length > 20 || new Set(ids).size !== ids.length) throw refused()
    return archivePreview(
      await request(context, path(scope) + '/preview', signal, {
        revision,
        notice_ids: ids.map(id),
      }),
      scope,
    )
  },
  apply: async (context: string, scope: NoticeFamily, identifier: string, signal: AbortSignal) => {
    const result = archiveResult(
      await request(context, path(scope) + '/apply', signal, {
        preview_id: id(identifier),
        confirm: true,
      }),
      scope,
    )
    if (result.id !== identifier) throw refused()
    return result
  },
  receipt: async (
    context: string,
    scope: NoticeFamily,
    identifier: string,
    signal: AbortSignal,
  ) => {
    const result = archivePreview(
      await request(context, path(scope) + '/previews/' + id(identifier), signal),
      scope,
    )
    if (result.id !== identifier) throw refused()
    return result
  },
  record: async (context: string, scope: NoticeFamily, identifier: string, signal: AbortSignal) => {
    const result = archivePreview(
      await request(context, path(scope) + '/records/' + id(identifier), signal),
      scope,
    )
    if (result.id !== identifier || result.state !== 'applied') throw refused()
    return result
  },
  history: async (context: string, scope: NoticeFamily, start: number, signal: AbortSignal) => {
    position(start, 980)
    return archiveHistory(
      await request(context, path(scope) + '/records?start=' + start, signal),
      scope,
      start,
    )
  },
  requests: async (context: string, scope: NoticeFamily, start: number, signal: AbortSignal) => {
    position(start, 2480)
    return archiveRequests(
      await request(context, path(scope) + '/requests?start=' + start, signal),
      scope,
      start,
    )
  },
  recordedRequest: async (
    context: string,
    scope: NoticeFamily,
    identifier: string,
    signal: AbortSignal,
  ) => {
    const result = archiveAttempt(
      await request(context, path(scope) + '/requests/' + id(identifier), signal),
      scope,
    )
    if (result.id !== identifier) throw refused()
    return result
  },
}
export type NoticeArchivesApi = typeof noticeArchivesApi
