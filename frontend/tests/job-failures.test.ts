import assert from 'node:assert/strict'
import { test } from 'node:test'
import { setImmediate } from 'node:timers/promises'
import { jobFailuresApi, parseJobFailuresPage } from '../src/api/job-failures.ts'
import { JobFailuresController } from '../src/features/alerts/job-failures-controller.ts'

const stamp = '2026-10-24T12:00:00.123456Z'
const record = {
  id: 'b'.repeat(32),
  kind: 'portal_health',
  attempt: 1,
  created_at: '2026-10-24T11:59:00Z',
  started_at: '2026-10-24T11:59:01Z',
  finished_at: stamp,
  trace_evidence: 'matched_failed',
  trace_id: 'c'.repeat(32),
}
const page = {
  records: [record],
  start: 0,
  next_start: -1,
  examined: 1,
  limited: false,
  at_limit: false,
  checked_at: stamp,
}
const account = { state: 'authenticated', context_id: 'account-a', csrf_token: 'synthetic' }
function windowFor(t: { after: (fn: () => void) => void }, events: string[]) {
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
test('failed job page allowlists evidence, retains honest trace uncertainty and enforces exact bounds', () => {
  const result = parseJobFailuresPage(
    {
      ...page,
      raw: 'private-marker',
      records: [{ ...record, raw: 'private-marker', result: { token: 'private-marker' } }],
    },
    0,
  )
  assert.equal(result.records[0].id, record.id)
  assert.doesNotMatch(JSON.stringify(result), /private-marker|raw|token/)
  assert.equal(
    parseJobFailuresPage({ ...page, records: [], examined: 20, limited: true, next_start: 20 }, 0)
      .next_start,
    20,
  )
  assert.equal(
    parseJobFailuresPage(
      {
        ...page,
        records: [{ ...record, trace_evidence: 'missing', trace_id: null }],
        limited: true,
      },
      0,
    ).records[0].id,
    record.id,
  )
  assert.equal(
    parseJobFailuresPage(
      { ...page, start: 10000, examined: 20, records: [], at_limit: true, limited: true },
      10000,
    ).next_start,
    -1,
  )
  for (const patch of [
    { start: 20 },
    { next_start: 1 },
    { next_start: 20 },
    { next_start: 10020 },
    { examined: true },
    { examined: 0 },
    { limited: 'false' },
    { at_limit: 1 },
    { at_limit: true, limited: true },
    { records: [record, record], examined: 2 },
    { records: Array(21).fill(record) },
    { records: [{ ...record, trace_id: null }] },
    { records: [{ ...record, trace_evidence: 'missing' }], limited: true },
    { records: [{ ...record, kind: 'native_bulk_write' }] },
    {
      records: [{ ...record, trace_evidence: { toString: () => 'missing' }, trace_id: null }],
      limited: true,
    },
    { records: [{ ...record, attempt: 6 }] },
    { records: [{ ...record, finished_at: '2026-10-24T12:00:00.123457Z' }] },
    { records: [{ ...record, started_at: '2026-10-24T12:00:00.123457Z' }] },
    { records: [{ ...record, finished_at: '2026-02-30T12:00:00Z' }] },
  ])
    assert.throws(() => parseJobFailuresPage({ ...page, ...patch }, 0), /bounded private record/)
  assert.throws(
    () =>
      parseJobFailuresPage(
        { ...page, examined: 2, records: [{ ...record, id: 'a'.repeat(32) }, record] },
        0,
      ),
    /bounded private record/,
  )
})

test('failure pages use fixed read-only route, exact account checks and no activity or mutation event', async (t) => {
  const events: string[] = [],
    calls: { path: string; options?: RequestInit }[] = []
  windowFor(t, events)
  t.mock.method(
    globalThis,
    'fetch',
    async (input: string | URL | Request, options?: RequestInit) => {
      const path = String(input)
      calls.push({ path, options })
      return Response.json(path === '/api/auth/session' ? account : page)
    },
  )
  const result = await jobFailuresApi.page('account-a', 0, new AbortController().signal)
  assert.equal(result.records[0].id, record.id)
  assert.deepEqual(
    calls.map((item) => item.path),
    ['/api/auth/session', '/api/alerts/job-failures?start=0', '/api/auth/session'],
  )
  assert(calls.every((item) => !item.options?.method || item.options.method === 'GET'))
  assert.equal(new Headers(calls[1].options?.headers).get('X-Console-Request'), '1')
  assert.equal(calls[1].options?.cache, 'no-store')
  assert.deepEqual(events, [])
  calls.length = 0
  await assert.rejects(
    jobFailuresApi.page('account-a', 1, new AbortController().signal),
    /bounded private record/,
  )
  assert.equal(calls.length, 0)
})

test('failure reads withhold an account change after storage and preserve safe 401 revocation', async (t) => {
  const events: string[] = []
  windowFor(t, events)
  let sessions = 0,
    reads = 0,
    unauthorized = false
  t.mock.method(globalThis, 'fetch', async (input: string | URL | Request) => {
    if (String(input) === '/api/auth/session') {
      sessions++
      return Response.json(
        sessions > 1 && !unauthorized ? { ...account, context_id: 'account-b' } : account,
      )
    }
    reads++
    return unauthorized
      ? Response.json({ detail: 'Saved evidence is unavailable.' }, { status: 401 })
      : Response.json(page)
  })
  await assert.rejects(
    jobFailuresApi.page('account-a', 0, new AbortController().signal),
    /account changed/,
  )
  assert.equal(reads, 1)
  unauthorized = true
  await assert.rejects(
    jobFailuresApi.page('account-a', 0, new AbortController().signal),
    /Saved job failure evidence is unavailable/,
  )
  assert.deepEqual(events, ['console-session-expired'])
})

test('failure read never exposes arbitrary gateway detail or malformed successful response text', async (t) => {
  const events: string[] = []
  windowFor(t, events)
  for (const respond of [
    () => Response.json({ detail: 'private-gateway-marker' }, { status: 503 }),
    () => new Response('private-gateway-marker', { status: 200 }),
  ]) {
    let reads = 0
    const mock = t.mock.method(globalThis, 'fetch', async (input: string | URL | Request) => {
      if (String(input) === '/api/auth/session') return Response.json(account)
      reads++
      return respond()
    })
    await assert.rejects(
      jobFailuresApi.page('account-a', 0, new AbortController().signal),
      (error: Error) => {
        assert.doesNotMatch(error.message, /private-gate/)
        return true
      },
    )
    assert.equal(reads, 1)
    mock.mock.restore()
  }
})

test('failure view has no automatic read and disposal aborts old replies through reactivation', async () => {
  let resolve!: (value: ReturnType<typeof parseJobFailuresPage>) => void
  let firstSignal!: AbortSignal
  const older = parseJobFailuresPage({ ...page, start: 20 }, 20)
  let reads = 0
  const controller = new JobFailuresController('account-a', {
    page: async (_context, start, signal) => {
      reads++
      if (start === 0) {
        firstSignal = signal
        return await new Promise((done) => {
          resolve = done
        })
      }
      return older
    },
  })
  controller.activate()
  assert.equal(reads, 0)
  const pending = controller.page()
  await setImmediate()
  assert.equal(controller.snapshot().page, null)
  controller.dispose()
  assert.equal(firstSignal.aborted, true)
  controller.activate()
  await controller.page(20)
  resolve(parseJobFailuresPage(page, 0))
  await pending
  assert.equal(controller.snapshot().page?.start, 20)
  assert.equal(controller.snapshot().busy, false)
  controller.dispose()
  assert.equal(controller.snapshot().page, null)
})

test('failure page replacement withdraws earlier evidence and refuses a mismatched page without retry', async () => {
  let calls = 0
  const controller = new JobFailuresController('account-a', {
    page: async () => {
      calls++
      return parseJobFailuresPage(page, 0)
    },
  })
  await controller.page(0)
  assert.equal(controller.snapshot().page?.records[0].id, record.id)
  const pending = controller.page(20)
  assert.equal(controller.snapshot().page, null)
  await pending
  assert.equal(controller.snapshot().page, null)
  assert.match(controller.snapshot().error!, /bounded private record/)
  assert.equal(calls, 2)
})
