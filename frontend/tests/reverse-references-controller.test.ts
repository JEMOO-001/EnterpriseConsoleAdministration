import assert from 'node:assert/strict'
import { afterEach, test } from 'node:test'
import type {
  ReverseBatchResult,
  ReverseIndexRun,
  ReverseIndexStatus,
  ReverseReferenceReport,
  UrlReferenceReport,
} from '../src/api/reverse-reference-types.ts'
import { UrlSelectionChanged } from '../src/api/reverse-references.ts'
import { ConsoleReadError } from '../src/api/session-read.ts'
import {
  ReverseReferencesController,
  type ReverseReferencesClient,
} from '../src/features/dependencies/reverse-references-controller.ts'

const ITEM = 'f'.repeat(32)
const RUN = '1'.repeat(32)
const realFetch = globalThis.fetch
const realWindow = globalThis.window

afterEach(() => {
  globalThis.fetch = realFetch
  globalThis.window = realWindow
})

function run(revision: number, run_id = RUN): ReverseIndexRun {
  return {
    run_id,
    revision,
    status: 'walking',
    blocked_reason: null,
    tie_uncertain: false,
    pages_completed: revision,
    sources: { parsed: revision, limited: 0, unsupported: 0, unreadable: 0 },
    edges: revision,
    started_at: '2026-10-22T10:00:00Z',
    updated_at: '2026-10-22T10:01:00Z',
    finished_at: null,
  }
}

function status(current: ReverseIndexRun | null): ReverseIndexStatus {
  return {
    run: current,
    page_size: 50,
    max_sources: 20000,
    max_edges: 100000,
    limitations: ['Item-ID references only.'],
    checked_at: '2026-10-22T10:02:00Z',
  }
}

function report(run_id = RUN, revision = 1): ReverseReferenceReport {
  return {
    target: {
      id: ITEM,
      title: 'Target',
      item_type: 'Feature Service',
      owner: 'o',
      sharing: 'org',
      modified_ms: null,
      tags: [],
      url: null,
      portal_item_url: `https://portal.test/home/item.html?id=${ITEM}`,
    },
    run_id,
    index: run(revision, run_id),
    matches: [],
    start: 0,
    next_start: null,
    withheld: false,
    partial: false,
    limitations: [],
    scope: 'Synthetic',
    checked_at: '2026-10-22T10:02:00Z',
  }
}

/** The actual server URL-report root shape; no item-ID lookup keys. */
function urlReport(target_url: string, index: ReverseIndexRun, start = 0): UrlReferenceReport {
  return {
    target_url,
    index,
    matches: [],
    start,
    next_start: null,
    withheld: false,
    partial: false,
    limitations: ['Bounded current source page.'],
    scope: 'Synthetic',
    checked_at: '2026-10-22T10:02:00Z',
  }
}

function fake(overrides: Partial<ReverseReferencesClient> = {}) {
  const calls: string[] = []
  let current = status(run(1))
  const api: ReverseReferencesClient = {
    status: async () => {
      calls.push('status')
      return current
    },
    start: async () => {
      calls.push('start')
      current = status(run(0))
      return current
    },
    batch: async (_, sent): Promise<ReverseBatchResult> => {
      calls.push(`batch:${sent.revision}`)
      current = status(run(sent.revision + 1))
      return { outcome: 'advanced', run: current.run!, checked_at: current.checked_at }
    },
    refresh: async (_, sent, source_id) => {
      calls.push(`refresh:${source_id}:${sent.revision}`)
      current = status({ ...sent, revision: sent.revision + 1 })
      return { source_id, run: current.run!, checked_at: current.checked_at }
    },
    rebuild: async () => {
      calls.push('rebuild')
      current = status(run(0, '2'.repeat(32)))
      return current
    },
    remove: async () => {
      calls.push('remove')
      current = status(null)
      return current
    },
    lookup: async (id, start) => {
      calls.push(`lookup:${id}:${start}`)
      return report(current.run?.run_id, current.run?.revision)
    },
    lookupUrl: async (_, sent, url, start) => {
      calls.push(`url:${url}:${start}`)
      return urlReport(url, sent, start)
    },
    ...overrides,
  }
  return { api, calls }
}

test('loading reads saved status only; lookups need an explicit request bound to the current run', async () => {
  const { api, calls } = fake()
  const controller = new ReverseReferencesController('ctx', ITEM, { api })
  await controller.load()
  assert.deepEqual(calls, ['status'])
  await controller.lookup(0)
  assert.equal(controller.getSnapshot().report?.run_id, RUN)
  // A change withdraws the lookup evidence and never fetches it again by itself.
  await controller.act('continue')
  assert.equal(controller.getSnapshot().report, null)
  assert.equal(controller.getSnapshot().status?.run?.revision, 2)
  assert.deepEqual(calls, ['status', `lookup:${ITEM}:0`, 'batch:1'])
  await controller.lookup(5)
  assert.deepEqual(calls, ['status', `lookup:${ITEM}:0`, 'batch:1'])
})

test('a status refresh withdraws a pending lookup and its late result', async () => {
  let release: (value: ReverseReferenceReport) => void = () => undefined
  let signal: AbortSignal | undefined
  const { api } = fake({
    lookup: (_, __, received) => {
      signal = received
      return new Promise((resolve) => (release = resolve))
    },
  })
  const controller = new ReverseReferencesController('ctx', ITEM, { api })
  await controller.load()
  const late = controller.lookup(0)
  await controller.load()
  assert.equal(signal?.aborted, true)
  release(report())
  await late
  assert.equal(controller.getSnapshot().report, null)
  assert.equal(controller.getSnapshot().busy, null)
})

test('refresh withdraws old lookup evidence and requires an explicit lookup of the new revision', async () => {
  const { api, calls } = fake()
  const controller = new ReverseReferencesController('ctx', ITEM, { api })
  await controller.load()
  await controller.lookup(0)
  await controller.refresh('a'.repeat(32))
  const snapshot = controller.getSnapshot()
  assert.equal(snapshot.report, null)
  assert.equal(snapshot.status?.run?.revision, 2)
  assert.equal(snapshot.outcome, 'refreshed')
  assert.deepEqual(calls, ['status', `lookup:${ITEM}:0`, `refresh:${'a'.repeat(32)}:1`])
})

test('an uncertain refresh is not repeated until a fresh status read reconciles it', async () => {
  let release: (() => void) | undefined
  let signal: AbortSignal | undefined
  const { api, calls } = fake({
    refresh: (_, __, ___, received) => {
      calls.push('refresh')
      signal = received
      return new Promise((_, reject) => {
        release = () => reject(new TypeError('network'))
      })
    },
  })
  const controller = new ReverseReferencesController('ctx', ITEM, { api })
  await controller.load()
  const pending = controller.refresh('a'.repeat(32))
  await controller.refresh('a'.repeat(32))
  assert.equal(calls.filter((call) => call === 'refresh').length, 1)
  assert.equal(signal?.aborted, false)
  release!()
  await pending
  assert.equal(controller.getSnapshot().uncertain, true)
  await controller.refresh('a'.repeat(32))
  await controller.lookup(0)
  assert.deepEqual(calls, ['status', 'refresh'])
  await controller.load()
  assert.equal(controller.getSnapshot().needsStatus, false)
  assert.deepEqual(calls, ['status', 'refresh', 'status'])
})

test('a deterministic refresh refusal is known, keeps its reason and still needs saved status', async () => {
  const reason =
    'The current configuration could not be fully checked. Your saved references were not replaced.'
  const { api, calls } = fake({
    refresh: async () => {
      calls.push('refresh')
      throw new ConsoleReadError(409, reason)
    },
  })
  const controller = new ReverseReferencesController('ctx', ITEM, { api })
  await controller.load()
  await controller.refresh('a'.repeat(32))
  const snapshot = controller.getSnapshot()
  assert.deepEqual([snapshot.needsStatus, snapshot.uncertain], [true, false])
  assert.equal(snapshot.error?.message, reason)
  assert.equal(snapshot.status?.run?.revision, 1)
  // Locked: no second refresh, change or lookup until saved status is read explicitly.
  await controller.refresh('a'.repeat(32))
  await controller.act('continue')
  await controller.lookup(0)
  assert.equal(controller.canChange(), false)
  assert.deepEqual(calls, ['status', 'refresh'])
  await controller.load()
  assert.deepEqual(
    [controller.getSnapshot().needsStatus, controller.getSnapshot().error],
    [false, null],
  )
  assert.equal(controller.canChange(), true)
  assert.deepEqual(calls, ['status', 'refresh', 'status'])
})

test('a lookup answer for a different run is withheld', async () => {
  const { api } = fake({ lookup: async () => report('3'.repeat(32)) })
  const controller = new ReverseReferencesController('ctx', ITEM, { api })
  await controller.load()
  await controller.lookup(0)
  const snapshot = controller.getSnapshot()
  assert.equal(snapshot.report, null)
  assert.deepEqual([snapshot.needsStatus, snapshot.stale], [true, true])
  assert.match(snapshot.error?.message ?? '', /Check status, then look up again/)
})

test('a lookup that read a newer revision of the same run waits for fresh status before an explicit retry', async () => {
  let server = status(run(1))
  const calls: string[] = []
  const { api } = fake({
    status: async () => {
      calls.push('status')
      return server
    },
    lookup: async (_, start) => {
      calls.push(`lookup:${start}`)
      return report(server.run?.run_id, server.run?.revision)
    },
  })
  const controller = new ReverseReferencesController('ctx', ITEM, { api })
  await controller.load()
  server = status(run(2)) // Another tab indexed the next page of the same run.
  await controller.lookup(0)
  let snapshot = controller.getSnapshot()
  assert.equal(snapshot.report, null)
  assert.deepEqual([snapshot.needsStatus, snapshot.stale, snapshot.uncertain], [true, true, false])
  // Locked: no repeated native lookup against the stale revision.
  await controller.lookup(0)
  await controller.act('continue')
  assert.deepEqual(calls, ['status', 'lookup:0'])
  // A fresh storage-only status reconciles the basis; the next lookup is explicit.
  await controller.load()
  snapshot = controller.getSnapshot()
  assert.deepEqual([snapshot.needsStatus, snapshot.stale, snapshot.error], [false, false, null])
  assert.equal(snapshot.status?.run?.revision, 2)
  assert.equal(snapshot.report, null)
  assert.deepEqual(calls, ['status', 'lookup:0', 'status'])
  await controller.lookup(0)
  assert.equal(controller.getSnapshot().report?.index?.revision, 2)
  assert.deepEqual(calls, ['status', 'lookup:0', 'status', 'lookup:0'])
})

test('an unverified change outcome locks every control until a fresh status read succeeds', async () => {
  let statusFails = false
  let batchFails = true
  const { api, calls } = fake({
    batch: async (_, sent) => {
      calls.push(`batch:${sent.revision}`)
      if (batchFails) throw new TypeError('network')
      return { outcome: 'advanced', run: run(2), checked_at: '2026-10-22T10:02:00Z' }
    },
  })
  const original = api.status
  api.status = async (signal) => {
    if (statusFails) {
      calls.push('status-failed')
      throw new TypeError('offline')
    }
    return original(signal)
  }
  const controller = new ReverseReferencesController('ctx', ITEM, { api })
  await controller.load()
  await controller.act('continue')
  assert.deepEqual(
    [controller.getSnapshot().needsStatus, controller.getSnapshot().uncertain],
    [true, true],
  )
  batchFails = false
  await controller.act('continue')
  await controller.lookup(0)
  assert.equal(controller.canChange(), false)
  // A failed or cancelled status read never unlocks the old run and revision.
  statusFails = true
  await controller.load()
  assert.equal(controller.getSnapshot().needsStatus, true)
  await controller.act('continue')
  statusFails = false
  await controller.load()
  assert.deepEqual(
    [controller.getSnapshot().needsStatus, controller.getSnapshot().uncertain],
    [false, false],
  )
  assert.deepEqual(calls, ['status', 'batch:1', 'status-failed', 'status'])
  assert.equal(controller.canChange(), true)
})

test('a known refusal is distinguishable from an uncertain outcome but still needs fresh status', async () => {
  const { api, calls } = fake({
    batch: async () => {
      calls.push('batch')
      throw new ConsoleReadError(409, 'Your reverse-reference index changed since it was read.')
    },
  })
  const controller = new ReverseReferencesController('ctx', ITEM, { api })
  await controller.load()
  await controller.act('continue')
  const snapshot = controller.getSnapshot()
  assert.deepEqual([snapshot.needsStatus, snapshot.uncertain], [true, false])
  assert.match(snapshot.error?.message ?? '', /changed since it was read/)
  await controller.act('continue')
  assert.deepEqual(calls, ['status', 'batch'])
})

test('disposal aborts a pending change and withholds its late result', async () => {
  let release: (value: ReverseBatchResult) => void = () => undefined
  let signal: AbortSignal | undefined
  const { api } = fake({
    batch: (_, __, received) => {
      signal = received
      return new Promise((resolve) => (release = resolve))
    },
  })
  const controller = new ReverseReferencesController('ctx', ITEM, { api })
  await controller.load()
  const pending = controller.act('continue')
  assert.equal(controller.canChange(), false)
  controller.dispose()
  assert.equal(signal?.aborted, true)
  release({ outcome: 'advanced', run: run(2), checked_at: '2026-10-22T10:02:00Z' })
  await pending
  assert.equal(controller.getSnapshot().status, null)
})

test('an account switch during a real pending change never dispatches the old late 401', async () => {
  const events: string[] = []
  globalThis.window = {
    dispatchEvent: (event: Event) => events.push(event.type),
  } as unknown as Window & typeof globalThis
  let release: ((response: Response) => void) | undefined
  const statusBody = {
    run: { ...run(1), updated_at: '2026-10-22T10:01:00Z' },
    page_size: 50,
    max_sources: 20000,
    max_edges: 100000,
    limitations: ['Item-ID references only.'],
    checked_at: '2026-10-22T10:02:00Z',
  }
  globalThis.fetch = (async (input: RequestInfo | URL) => {
    const path = String(input)
    if (path === '/api/references/index')
      return new Response(JSON.stringify(statusBody), { status: 200 })
    if (path === '/api/auth/session')
      return new Response(
        JSON.stringify({ state: 'authenticated', context_id: 'old', csrf_token: 'synthetic' }),
        { status: 200 },
      )
    return new Promise<Response>((resolve) => (release = resolve))
  }) as typeof fetch
  const old = new ReverseReferencesController('old', ITEM)
  await old.load()
  assert.equal(old.getSnapshot().status?.run?.revision, 1)
  const pending = old.act('continue')
  for (let attempt = 0; attempt < 50 && !release; attempt++)
    await new Promise<void>((resolve) => setImmediate(resolve))
  assert.ok(release, 'the change request was sent')
  old.dispose() // The replacement account's scope starts empty.
  const replacement = new ReverseReferencesController('new', ITEM)
  release(new Response(JSON.stringify({ detail: 'expired' }), { status: 401 }))
  await pending
  assert.deepEqual(events, [])
  assert.equal(old.getSnapshot().status, null)
  assert.equal(replacement.getSnapshot().status, null)
  assert.equal(replacement.getSnapshot().uncertain, false)
})

const URL_ADDRESS = 'https://service.test/server/rest/services/S/FeatureServer/0'

test('URL evidence needs explicit pages and is withdrawn on input edits or index changes', async () => {
  const { api, calls } = fake()
  const controller = new ReverseReferencesController('ctx', ITEM, { api })
  await controller.load()
  assert.deepEqual(calls, ['status'])
  await controller.lookupUrl(URL_ADDRESS, 0)
  assert.equal(controller.getSnapshot().urlReport?.target_url, URL_ADDRESS)
  controller.clearUrlReport()
  assert.equal(controller.getSnapshot().urlReport, null)
  await controller.lookupUrl(URL_ADDRESS, 10)
  assert.equal(controller.getSnapshot().urlReport?.start, 10)
  await controller.act('continue')
  assert.equal(controller.getSnapshot().urlReport, null)
  assert.deepEqual(calls, ['status', `url:${URL_ADDRESS}:0`, `url:${URL_ADDRESS}:10`, 'batch:1'])
})

test('a URL revision refusal locks controls until explicit saved status without uncertain mutation or replay', async () => {
  let calls = 0
  const fakeClient = fake({
    lookupUrl: async () => {
      calls++
      throw new ConsoleReadError(409, 'changed')
    },
  })
  const controller = new ReverseReferencesController('ctx', ITEM, { api: fakeClient.api })
  await controller.load()
  await controller.lookupUrl(URL_ADDRESS, 0)
  assert.equal(controller.getSnapshot().needsStatus, true)
  assert.equal(controller.getSnapshot().uncertain, false)
  assert.equal(controller.getSnapshot().stale, true)
  await controller.lookupUrl(URL_ADDRESS, 0)
  assert.equal(calls, 1)
  await controller.load()
  assert.equal(calls, 1)
  assert.equal(controller.getSnapshot().needsStatus, false)
})

test('a coherent URL answer for a different saved selection requires explicit status', async () => {
  const { api } = fake({
    lookupUrl: async () => {
      throw new UrlSelectionChanged()
    },
  })
  const controller = new ReverseReferencesController('ctx', ITEM, { api })
  await controller.load()
  await controller.lookupUrl(URL_ADDRESS, 0)
  assert.equal(controller.getSnapshot().stale, true)
  assert.equal(controller.getSnapshot().needsStatus, true)
  assert.equal(controller.getSnapshot().urlReport, null)
  assert.equal(controller.getSnapshot().uncertain, false)
})

test('status replacement aborts a pending URL check and withholds its late evidence', async () => {
  let release:
    ((value: Awaited<ReturnType<ReverseReferencesClient['lookupUrl']>>) => void) | undefined
  let signal: AbortSignal | undefined
  const fakeClient = fake({
    lookupUrl: (_, __, ___, ____, received) => {
      signal = received
      return new Promise((resolve) => {
        release = resolve
      })
    },
  })
  const controller = new ReverseReferencesController('ctx', ITEM, { api: fakeClient.api })
  await controller.load()
  const pending = controller.lookupUrl(URL_ADDRESS, 0)
  await controller.load()
  assert.equal(signal?.aborted, true)
  release!(urlReport(URL_ADDRESS, run(1)))
  await pending
  assert.equal(controller.getSnapshot().urlReport, null)
  assert.equal(controller.getSnapshot().uncertain, false)
})

test('an ordinary URL failure stays with its address, clears on edit and never unlocks a status lock', async () => {
  const calls: string[] = []
  const { api } = fake({
    lookupUrl: async (_, __, url, start) => {
      calls.push(`url:${url}:${start}`)
      throw new ConsoleReadError(503, 'Operation storage is unavailable.')
    },
  })
  const controller = new ReverseReferencesController('ctx', ITEM, { api })
  await controller.load()
  await controller.lookupUrl(URL_ADDRESS, 0)
  let snapshot = controller.getSnapshot()
  assert.equal(snapshot.urlError?.url, URL_ADDRESS)
  assert.equal(snapshot.urlError?.error.message, 'Operation storage is unavailable.')
  // Not the item-ID error area, not a status lock and not a pending mutation.
  assert.deepEqual([snapshot.error, snapshot.needsStatus, snapshot.uncertain], [null, false, false])
  assert.equal(controller.canChange(), true)
  controller.clearUrlReport()
  assert.equal(controller.getSnapshot().urlError, null)
  // A status read and an item lookup also withdraw an earlier URL error.
  await controller.lookupUrl(URL_ADDRESS, 0)
  await controller.load()
  assert.equal(controller.getSnapshot().urlError, null)
  await controller.lookupUrl(URL_ADDRESS, 0)
  await controller.lookup(0)
  assert.equal(controller.getSnapshot().urlError, null)
  // An item lookup failure stays in the item area, never the URL form.
  const failing = fake({
    lookup: async () => {
      throw new ConsoleReadError(503, 'item lookup failed')
    },
  })
  const items = new ReverseReferencesController('ctx', ITEM, { api: failing.api })
  await items.load()
  await items.lookup(0)
  assert.equal(items.getSnapshot().urlError, null)
  assert.equal(items.getSnapshot().error?.message, 'item lookup failed')
  // Editing the address after a stale 409 does not unlock controls or skip the status read.
  const stale = fake({
    lookupUrl: async () => {
      throw new ConsoleReadError(409, 'changed')
    },
  })
  const locked = new ReverseReferencesController('ctx', ITEM, { api: stale.api })
  await locked.load()
  await locked.lookupUrl(URL_ADDRESS, 0)
  locked.clearUrlReport()
  snapshot = locked.getSnapshot()
  assert.deepEqual([snapshot.needsStatus, snapshot.stale, snapshot.urlError], [true, true, null])
  assert.equal(locked.canChange(), false)
  // No URL check was repeated automatically by any of these steps.
  assert.deepEqual(calls, [`url:${URL_ADDRESS}:0`, `url:${URL_ADDRESS}:0`, `url:${URL_ADDRESS}:0`])
})

test('disposal during a URL check aborts it and withholds a late failure or report', async () => {
  for (const late of ['error', 'report'] as const) {
    let settle: ((value: UrlReferenceReport) => void) | undefined
    let signal: AbortSignal | undefined
    const { api } = fake({
      lookupUrl: (_, __, ___, ____, received) => {
        signal = received
        return new Promise<UrlReferenceReport>((resolve, reject) => {
          settle = (value) =>
            late === 'error' ? reject(new ConsoleReadError(503, 'late')) : resolve(value)
        })
      },
    })
    const controller = new ReverseReferencesController('ctx', ITEM, { api })
    await controller.load()
    const pending = controller.lookupUrl(URL_ADDRESS, 0)
    controller.dispose()
    assert.equal(signal?.aborted, true)
    settle!(urlReport(URL_ADDRESS, run(1)))
    await pending
    const snapshot = controller.getSnapshot()
    assert.deepEqual([snapshot.urlError, snapshot.urlReport, snapshot.status], [null, null, null])
  }
})

/** The real API over a fetch spy: saved status, a same-account session and one URL-check reply. */
function realUrlApi(reply: () => Promise<Response>) {
  const paths: string[] = []
  globalThis.window = {
    dispatchEvent: () => true,
  } as unknown as Window & typeof globalThis
  globalThis.fetch = (async (input: RequestInfo | URL) => {
    const path = String(input)
    paths.push(path)
    if (path === '/api/references/index')
      return new Response(JSON.stringify(status(run(1))), { status: 200 })
    if (path === '/api/auth/session')
      return new Response(
        JSON.stringify({ state: 'authenticated', context_id: 'ctx', csrf_token: 'synthetic' }),
        { status: 200 },
      )
    return reply()
  }) as typeof fetch
  return paths
}

test('a local request-size refusal reaches the URL form as an input refusal with no request sent', async () => {
  const paths = realUrlApi(async () => new Response('{}', { status: 200 }))
  // Independent oracle: the unchanged server wire contract (BrowserBoundary.MAX_JSON_BYTES).
  const WIRE_LIMIT = 8192
  const bytes = (url: string) =>
    new TextEncoder().encode(JSON.stringify({ run_id: RUN, revision: 1, url, start: 0 })).length
  const address = (accents: number, ascii: number) =>
    `https://service.test/${'a'.repeat(ascii)}${'é'.repeat(accents)}/FeatureServer`
  const remaining = WIRE_LIMIT - bytes(address(0, 0))
  const overLimit = address(Math.floor(remaining / 2), (remaining % 2) + 1)
  assert.equal(bytes(overLimit), WIRE_LIMIT + 1)
  const controller = new ReverseReferencesController('ctx', ITEM)
  await controller.load()
  await controller.lookupUrl(overLimit, 0)
  const snapshot = controller.getSnapshot()
  assert.equal(snapshot.urlError?.url, overLimit)
  // The URL error state classifies this local size refusal as a refusal of the address itself.
  assert.equal(snapshot.urlError?.inputInvalid, true)
  assert.deepEqual([snapshot.error, snapshot.needsStatus, snapshot.uncertain], [null, false, false])
  assert.equal(controller.canChange(), true)
  // Only the storage status read happened: no session read and no URL-check request.
  assert.deepEqual(paths, ['/api/references/index'])
})

test('server input refusal is distinct from availability failures, without locks or replay', async () => {
  for (const [label, reply, inputInvalid] of [
    [
      '422',
      async () => new Response(JSON.stringify({ detail: 'Invalid.' }), { status: 422 }),
      true,
    ],
    [
      '503',
      async () => new Response(JSON.stringify({ detail: 'Unavailable.' }), { status: 503 }),
      false,
    ],
    [
      '504',
      async () => new Response(JSON.stringify({ detail: 'Timed out.' }), { status: 504 }),
      false,
    ],
    [
      '401',
      async () => new Response(JSON.stringify({ detail: 'Expired.' }), { status: 401 }),
      false,
    ],
    [
      'network',
      async () => {
        throw new TypeError('synthetic network failure')
      },
      false,
    ],
  ] as const) {
    const paths = realUrlApi(reply)
    const controller = new ReverseReferencesController('ctx', ITEM)
    await controller.load()
    await controller.lookupUrl(URL_ADDRESS, 0)
    const snapshot = controller.getSnapshot()
    assert.equal(snapshot.urlError?.url, URL_ADDRESS, label)
    assert.equal(snapshot.urlError?.inputInvalid, inputInvalid, label)
    // A URL read failure is never a status lock, a stale result or an uncertain change.
    assert.deepEqual(
      [snapshot.error, snapshot.needsStatus, snapshot.uncertain, snapshot.stale],
      [null, false, false, false],
      label,
    )
    // One explicit check, one POST: nothing was retried.
    assert.equal(paths.filter((path) => path === '/api/references/url-lookup').length, 1, label)
  }
})
