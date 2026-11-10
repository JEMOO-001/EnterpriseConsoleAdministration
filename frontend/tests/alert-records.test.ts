import assert from 'node:assert/strict'
import { test } from 'node:test'
import { setImmediate } from 'node:timers/promises'
import {
  alertRecordsApi,
  parseSavedOutcome,
  parseSavedOutcomePage,
} from '../src/api/alert-records.ts'
import { AlertRecordsController } from '../src/features/alerts/alert-records-controller.ts'
import { AlertsController } from '../src/features/alerts/alerts-controller.ts'
import { ConsoleReadError } from '../src/api/session-read.ts'
import type { AlertsStatus, Preview, Evaluation } from '../src/api/alerts.ts'

const ticket = 'a'.repeat(32),
  anchor = 'b'.repeat(32),
  eventId = 'c'.repeat(32)
const stamp = '2026-10-24T12:00:00Z'
const evidence = { anchor_id: anchor, decision: 'unknown' as const, observations: [] }
const preview: Preview = {
  id: ticket,
  probe: 'portal',
  revision: 0,
  created_at: stamp,
  expires_at: '2026-10-24T12:02:00Z',
  evidence,
  proposed: 'unknown',
  state: 'preview',
  result: null,
}
const event: Evaluation = {
  id: eventId,
  probe: 'portal',
  revision: 1,
  evaluated_at: stamp,
  evidence,
  outcome: 'unknown',
  inbox: false,
  alert_id: null,
  active_alert: null,
  active_since: null,
}
const committed: Preview = { ...preview, state: 'applied', result: event }
const outcome = { preview: committed, checked_at: stamp }
const page = { records: [committed], start: 0, next_start: -1, limited: false, checked_at: stamp }
const status: AlertsStatus = {
  rules: ['portal', 'sharing'].map((probe) => ({
    probe: probe as 'portal' | 'sharing',
    revision: 0,
    active_alert: null,
    active_since: null,
    active_evidence: null,
    last_evaluation: null,
  })),
  latest_job_id: anchor,
  checked_at: stamp,
}
const history = { events: [], next_start: -1, checked_at: stamp }
const auth = { state: 'authenticated', context_id: 'account-a', csrf_token: 'synthetic-csrf' }
function windowFor(t: { after: (fn: () => void) => void }, events: string[] = []) {
  const previous = Object.getOwnPropertyDescriptor(globalThis, 'window')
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
}
function adapter(write: () => void) {
  return {
    status: async () => status,
    history: async () => history,
    inspection: async () => ({ status, history }),
    preview: async () => preview,
    apply: async () => {
      write()
      throw new Error('The evaluation response was lost.')
    },
    receipt: async () => {
      throw new ConsoleReadError(404, 'The receipt is unavailable.')
    },
  }
}

test('saved outcomes allowlist exact committed proposals and bind page, reference and known result', () => {
  const parsed = parseSavedOutcome(
    {
      ...outcome,
      raw: 'synthetic-private',
      preview: {
        ...committed,
        raw: 'synthetic-private',
        result: { ...event, raw: 'synthetic-private' },
      },
    },
    ticket,
  )
  assert.doesNotMatch(JSON.stringify(parsed), /synthetic-private|raw/)
  assert.equal(parsed.preview.result?.id, eventId)
  assert.equal(
    parseSavedOutcomePage({ ...page, records: [], limited: true, next_start: 20 }, 0).next_start,
    20,
  )
  for (const patch of [
    { preview },
    { preview: { ...committed, id: eventId } },
    { preview: { ...committed, result: null } },
    { preview: { ...committed, result: { ...event, revision: 2 } } },
    { checked_at: '2026-02-30T12:00:00Z' },
  ])
    assert.throws(
      () => parseSavedOutcome({ ...outcome, ...patch }, ticket),
      /bounded private record/,
    )
  for (const patch of [
    { start: 20 },
    { next_start: 1 },
    { limited: 'false' },
    { records: [committed, committed] },
    { records: [preview] },
    { records: Array(21).fill(committed) },
  ])
    assert.throws(() => parseSavedOutcomePage({ ...page, ...patch }, 0), /bounded private record/)
})

test('durable read resolves only the exact unknown preview without resending or restoring consent', async () => {
  const changedEvidence = {
    ...evidence,
    observations: [
      {
        job_id: anchor,
        trace_id: null,
        finished_at: stamp,
        observed_at: null,
        state: 'degraded' as const,
      },
    ],
  }
  for (const reply of [
    outcome,
    { ...outcome, preview: { ...committed, id: eventId } },
    {
      ...outcome,
      preview: {
        ...committed,
        created_at: '2026-10-24T11:59:59Z',
        expires_at: '2026-10-24T12:01:59Z',
      },
    },
    {
      ...outcome,
      preview: {
        ...committed,
        evidence: changedEvidence,
        result: { ...event, evidence: changedEvidence },
      },
    },
    null,
  ]) {
    let writes = 0,
      reads = 0
    const records = {
      page: async () => page,
      record: async () => {
        reads++
        if (!reply) throw new ConsoleReadError(404, 'No saved outcome available.')
        return reply
      },
    }
    const controller = new AlertsController(
      'account-a',
      adapter(() => writes++),
      undefined,
      undefined,
      records,
    )
    await controller.load()
    await controller.preview('portal')
    await controller.apply()
    assert.equal(controller.snapshot().uncertain, true)
    await controller.record()
    assert.equal(reads, 1)
    assert.equal(controller.snapshot().uncertain, reply !== outcome)
    assert.equal(controller.snapshot().preview?.id, ticket)
    assert.equal(
      controller.snapshot().preview?.result?.id ?? null,
      reply === outcome ? eventId : null,
    )
    await controller.apply()
    assert.equal(writes, 1)
    controller.dispose()
  }
})

test('disposal withholds a late durable match even when a reader ignores abort', async () => {
  let finish!: (value: typeof outcome) => void
  let signal!: AbortSignal
  const records = {
    page: async () => page,
    record: (_context: string, _id: string, request: AbortSignal) => {
      signal = request
      return new Promise<typeof outcome>((resolve) => {
        finish = resolve
      })
    },
  }
  const controller = new AlertsController(
    'account-a',
    adapter(() => {}),
    undefined,
    undefined,
    records,
  )
  await controller.load()
  await controller.preview('portal')
  await controller.apply()
  const pending = controller.record()
  controller.dispose()
  assert.equal(signal.aborted, true)
  finish(outcome)
  await pending
  assert.equal(controller.snapshot().preview, null)
})

test('picker reads only explicit pages and withdraws selected records on edits, failures and disposal', async () => {
  const calls: number[] = []
  let fail = false
  const records = {
    page: async (_context: string, start: number) => {
      calls.push(start)
      if (fail) throw new Error('Unavailable')
      return page
    },
    record: async () => outcome,
  }
  const controller = new AlertRecordsController('account-a', records)
  controller.activate()
  assert.deepEqual(calls, [])
  await controller.page(0)
  await controller.inspect(ticket)
  assert.equal(controller.snapshot().record?.preview.id, ticket)
  controller.clearRecord()
  assert.equal(controller.snapshot().record, null)
  await controller.inspect(ticket)
  fail = true
  await controller.page(20)
  assert.deepEqual(calls, [0, 20])
  assert.equal(controller.snapshot().page, null)
  assert.equal(controller.snapshot().record, null)
  controller.dispose()
  assert.equal(controller.snapshot().error, null)
})

test('real saved-outcome API uses fixed private GETs with before/after account checks and no POST', async (t) => {
  windowFor(t)
  const calls: { path: string; options?: RequestInit }[] = []
  t.mock.method(globalThis, 'fetch', async (path: string, options?: RequestInit) => {
    calls.push({ path, options })
    return Response.json(path === '/api/auth/session' ? auth : path.includes('?') ? page : outcome)
  })
  const signal = new AbortController().signal
  for (const invalid of [-1, 1, 111020])
    await assert.rejects(alertRecordsApi.page('account-a', invalid, signal))
  await assert.rejects(alertRecordsApi.record('account-a', 'invalid', signal))
  assert.equal(calls.length, 0)
  assert.equal((await alertRecordsApi.record('account-a', ticket, signal)).preview.id, ticket)
  assert.deepEqual(
    calls.map((call) => call.path),
    ['/api/auth/session', '/api/alerts/records/' + ticket, '/api/auth/session'],
  )
  const read = calls[1].options!
  assert.equal(read.credentials, 'same-origin')
  assert.equal(read.cache, 'no-store')
  assert.equal(new Headers(read.headers).get('X-Console-Request'), '1')
  assert.equal(read.method ?? 'GET', 'GET')
  calls.length = 0
  assert.equal((await alertRecordsApi.page('account-a', 0, signal)).records[0].id, ticket)
  assert.ok(calls.every((call) => !call.options?.method || call.options.method === 'GET'))
})

test('a final account change rejects saved evidence while cancelled late401 cannot expire its replacement', async (t) => {
  const events: string[] = []
  windowFor(t, events)
  let sessions = 0
  const mock = t.mock.method(globalThis, 'fetch', async (path: string) =>
    Response.json(
      path === '/api/auth/session'
        ? { ...auth, context_id: ++sessions === 1 ? 'account-a' : 'account-b' }
        : outcome,
    ),
  )
  await assert.rejects(
    alertRecordsApi.record('account-a', ticket, new AbortController().signal),
    /account changed/,
  )
  mock.mock.restore()
  let finish!: (value: Response) => void
  t.mock.method(globalThis, 'fetch', (path: string) =>
    path === '/api/auth/session'
      ? Promise.resolve(Response.json(auth))
      : new Promise<Response>((resolve) => {
          finish = resolve
        }),
  )
  const request = new AbortController()
  const pending = alertRecordsApi.record('account-a', ticket, request.signal)
  await setImmediate()
  request.abort()
  finish(Response.json({ detail: 'Old account ended.' }, { status: 401 }))
  await assert.rejects(pending, { name: 'AbortError' })
  assert.deepEqual(events, [])
})
