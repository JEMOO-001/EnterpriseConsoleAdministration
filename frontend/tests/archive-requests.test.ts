import assert from 'node:assert/strict'
import { test } from 'node:test'
import { parseArchivePreview } from '../src/api/alert-archive-contract.ts'
import { setImmediate } from 'node:timers/promises'
import {
  archiveRequest,
  archiveRequestPage,
  archiveRequestsApi,
} from '../src/api/archive-requests.ts'
import { ArchiveRequestsController } from '../src/features/alerts/archive-requests-controller.ts'
import { AlertsController } from '../src/features/alerts/alerts-controller.ts'
import { alertArchiveApi } from '../src/api/alerts.ts'
import { ConsoleReadError } from '../src/api/session-read.ts'
import { authApi } from '../src/api/auth.ts'

const stamp = '2026-10-25T00:00:00Z'
const original = {
  id: 'a'.repeat(32),
  probe: 'portal',
  revision: 4,
  created_at: stamp,
  expires_at: '2026-10-25T00:02:00Z',
  event_ids: ['b'.repeat(32), 'c'.repeat(32)],
  retained_evaluations: 4,
  archived_evaluations: 0,
  active_alert: 'd'.repeat(32),
  latest_event_id: 'e'.repeat(32),
  state: 'preview',
  result: null,
}
test('archive original lifetime refuses a one-microsecond excess without rounding', () => {
  assert.throws(
    () => parseArchivePreview({ ...original, expires_at: '2026-10-25T00:02:00.000001Z' }),
    /bounded private record/,
  )
})

const saved = {
  id: original.id,
  probe: original.probe,
  revision: 5,
  archived_at: '2026-10-25T00:00:01Z',
  event_ids: original.event_ids,
  moved_count: 2,
  retained_evaluations: 2,
  archived_evaluations: 2,
}
const unknown = archiveRequest({
  id: original.id,
  requested_at: stamp,
  proposal: original,
  outcome: null,
  limited: false,
})
const known = archiveRequest({ ...unknown, outcome: saved })
const page = {
  records: [unknown],
  start: 0,
  next_start: -1,
  limited: false,
  checked_at: '2026-10-25T00:00:02Z',
}

test('archive requests project complete original and exact positive identity with no private extras', () => {
  const safe = archiveRequest({
    ...known,
    raw: 'private-marker',
    proposal: { ...original, raw: 'private-marker' },
    outcome: { ...saved, raw: 'private-marker' },
  })
  assert.doesNotMatch(JSON.stringify(safe), /private-marker|raw/)
  assert.equal(archiveRequest(unknown).outcome, null)
  for (const patch of [
    { id: 'f'.repeat(32) },
    { requested_at: original.expires_at },
    { limited: 'false' },
    { requested_at: '2026-10-24T23:59:59.999999Z' },
    { outcome: saved, limited: true },
    { proposal: { ...original, state: 'expired' } },
    { proposal: { ...original, event_ids: [original.latest_event_id] } },
    { proposal: { ...original, event_ids: [original.active_alert] } },
    { proposal: { ...original, retained_evaluations: 2 } },
    { outcome: { ...saved, event_ids: [...original.event_ids].reverse() } },
    { outcome: { ...saved, retained_evaluations: 3 } },
    { outcome: { ...saved, archived_at: original.expires_at } },
    { requested_at: '2026-10-25T00:00:01.000001Z', outcome: saved },
  ])
    assert.throws(() => archiveRequest({ ...unknown, ...patch }), /bounded private record/)
})
test('archive request pages keep empty limited continuation and reject order scope counts and future evidence', () => {
  assert.equal(
    archiveRequestPage({ ...page, records: [], limited: true, next_start: 20 }, 0).next_start,
    20,
  )
  for (const patch of [
    { start: 20 },
    { next_start: 40 },
    { records: [unknown, unknown] },
    { next_start: 20, records: [], limited: false },
    { checked_at: '2026-10-24T23:59:59Z' },
    { records: [{ ...unknown, limited: true }], limited: false },
  ])
    assert.throws(() => archiveRequestPage({ ...page, ...patch }, 0))
})
test('manual archive restoration never sends or restores consent and cannot replace or regress a duty', async () => {
  let writes = 0
  const api = {
    ...alertArchiveApi,
    apply: async () => {
      writes++
      return known.outcome!
    },
    receipt: async () => {
      throw new ConsoleReadError(404, 'missing')
    },
  }
  const controller = new AlertsController('account-a', undefined, api)
  assert.equal(controller.restoreArchiveRequest(unknown), true)
  assert.equal(controller.snapshot().uncertain, true)
  await controller.applyArchive()
  await controller.archiveReceipt()
  assert.equal(writes, 0)
  assert.equal(controller.snapshot().uncertain, true)
  const before = controller.snapshot()
  assert.equal(
    controller.restoreArchiveRequest({
      ...unknown,
      id: 'f'.repeat(32),
      proposal: { ...unknown.proposal, id: 'f'.repeat(32) },
    }),
    false,
  )
  assert.equal(
    controller.restoreArchiveRequest({
      ...unknown,
      proposal: { ...unknown.proposal, active_alert: null },
    }),
    false,
  )
  assert.equal(controller.snapshot(), before)
  assert.equal(controller.restoreArchiveRequest(known), true)
  assert.equal(controller.snapshot().archive?.state, 'applied')
  assert.equal(controller.restoreArchiveRequest(unknown), false)
  assert.equal(
    controller.restoreArchiveRequest({
      ...known,
      outcome: { ...known.outcome!, archived_at: '2026-10-25T00:00:02Z' },
    }),
    false,
  )
  assert.equal(writes, 0)
  controller.dispose()
  assert.equal(controller.restoreArchiveRequest(unknown), false)
})
test('the archive picker reads only explicitly and disposal withholds late private replies', async () => {
  let reads = 0,
    release!: (value: typeof unknown) => void,
    signal!: AbortSignal
  const controller = new ArchiveRequestsController('account-a', {
    page: async () => {
      reads++
      return page
    },
    record: async (_context, _id, supplied) => {
      reads++
      signal = supplied
      return await new Promise((resolve) => {
        release = resolve
      })
    },
  })
  controller.activate()
  assert.equal(reads, 0)
  await controller.page()
  const pending = controller.inspect(original.id)
  await setImmediate()
  controller.dispose()
  controller.activate()
  release(unknown)
  await pending
  assert.equal(reads, 2)
  assert.equal(signal.aborted, true)
  assert.equal(controller.snapshot().page, null)
  assert.equal(controller.snapshot().record, null)
})
test('actual archive request GETs bind selection account and safe503 without any action send', async (t) => {
  const calls: { path: string; options?: RequestInit }[] = []
  let mode = 'read',
    sessions = 0
  t.mock.method(
    globalThis,
    'fetch',
    async (input: string | URL | Request, options?: RequestInit) => {
      const path = String(input)
      calls.push({ path, options })
      if (path === '/api/auth/session') {
        sessions++
        return Response.json({
          state: 'authenticated',
          context_id: mode === 'changed' && sessions > 1 ? 'account-b' : 'account-a',
        })
      }
      if (mode === 'gateway')
        return Response.json({ detail: 'private-gateway-marker' }, { status: 503 })
      return Response.json(path.includes('?') ? page : unknown)
    },
  )
  await archiveRequestsApi.page('account-a', 0, new AbortController().signal)
  await archiveRequestsApi.record('account-a', original.id, new AbortController().signal)
  assert.deepEqual(
    calls.filter((call) => call.path.includes('/archive/')).map((call) => call.path),
    ['/api/alerts/archive/requests?start=0', '/api/alerts/archive/requests/' + original.id],
  )
  assert(calls.every((call) => !call.options?.method || call.options.method === 'GET'))
  const before = calls.length
  await assert.rejects(archiveRequestsApi.page('account-a', 1, new AbortController().signal))
  await assert.rejects(
    archiveRequestsApi.record('account-a', '../other', new AbortController().signal),
  )
  assert.equal(calls.length, before)
  mode = 'changed'
  sessions = 0
  await assert.rejects(
    archiveRequestsApi.record('account-a', original.id, new AbortController().signal),
    /account changed/,
  )
  mode = 'gateway'
  await assert.rejects(
    archiveRequestsApi.record('account-a', original.id, new AbortController().signal),
    (error: Error) => {
      assert.doesNotMatch(error.message, /private-gateway-marker/)
      return (error as ConsoleReadError).status === 503
    },
  )
})
test('untrusted session messages stay private and only current401 can revoke an account', async (t) => {
  const mock = t.mock.method(authApi, 'session', async () => {
    throw Error('The signed-in account changed. private-marker')
  })
  await assert.rejects(
    archiveRequestsApi.record('account-a', original.id, new AbortController().signal),
    (error: Error) => {
      assert.doesNotMatch(error.message, /private-marker|account changed/)
      return true
    },
  )
  mock.mock.restore()
  const events: string[] = [],
    previous = Object.getOwnPropertyDescriptor(globalThis, 'window')
  Object.defineProperty(globalThis, 'window', {
    configurable: true,
    value: {
      dispatchEvent: (event: Event) => {
        events.push(event.type)
        return true
      },
    },
  })
  t.after(() => {
    if (previous) Object.defineProperty(globalThis, 'window', previous)
    else Reflect.deleteProperty(globalThis, 'window')
  })
  let release!: (value: Response) => void
  t.mock.method(globalThis, 'fetch', async (input: string | URL | Request) => {
    if (String(input) === '/api/auth/session')
      return Response.json({ state: 'authenticated', context_id: 'account-a' })
    return await new Promise<Response>((resolve) => {
      release = resolve
    })
  })
  const abort = new AbortController(),
    pending = archiveRequestsApi.record('account-a', original.id, abort.signal)
  await setImmediate()
  abort.abort()
  release(Response.json({ detail: 'private-old-session' }, { status: 401 }))
  await assert.rejects(pending, { name: 'AbortError' })
  assert.deepEqual(events, [])
  const fresh = archiveRequestsApi.record('account-a', original.id, new AbortController().signal)
  await setImmediate()
  release(Response.json({ detail: 'private-current-session' }, { status: 401 }))
  await assert.rejects(fresh, (error: Error) => {
    assert.doesNotMatch(error.message, /private-current-session/)
    return (error as ConsoleReadError).status === 401
  })
  assert.deepEqual(events, ['console-session-expired'])
})
