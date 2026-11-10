import assert from 'node:assert/strict'
import { test } from 'node:test'
import { setImmediate } from 'node:timers/promises'
import { certificateEvidenceApi, certificatePage } from '../src/api/certificate-evidence.ts'
import { CertificateEvidenceController } from '../src/features/alerts/certificate-evidence-controller.ts'
import { ConsoleReadError } from '../src/api/session-read.ts'

const identifier = 'a'.repeat(32)
const observation = {
  target: 'edge',
  observed_at: '2026-10-25T00:00:01Z',
  valid_from: '2026-10-24T00:00:00Z',
  valid_until: '2026-10-31T00:00:01Z',
  band: 'critical',
}
const page = {
  job_id: identifier,
  snapshot_id: 'b'.repeat(32),
  collected_at: '2026-10-25T00:00:00Z',
  verified_snapshot: true,
  records: [observation],
  start: 0,
  next_start: -1,
  examined: 1,
  limited: false,
  checked_at: '2026-10-25T00:00:03Z',
}
test('saved certificate projection binds selection and classifies only at the original microsecond', () => {
  const safe = certificatePage(
    { ...page, raw: 'private-marker', records: [{ ...observation, message: 'private-marker' }] },
    identifier,
    0,
  )
  assert.doesNotMatch(JSON.stringify(safe), /private-marker|message|raw/)
  for (const [valid_until, band] of [
    ['2026-11-01T00:00:00.999999Z', 'critical'],
    ['2026-11-01T00:00:01Z', 'warning'],
    ['2026-11-24T00:00:00.999999Z', 'warning'],
    ['2026-11-24T00:00:01Z', 'normal'],
  ])
    assert.equal(
      certificatePage({ ...page, records: [{ ...observation, valid_until, band }] }, identifier, 0)
        .records[0].band,
      band,
    )
  const old = certificatePage({ ...page, checked_at: '2026-11-01T00:00:01Z' }, identifier, 0)
  assert.equal(old.records[0].band, 'critical')
  for (const patch of [
    { job_id: 'f'.repeat(32) },
    { verified_snapshot: 'true' },
    { limited: 0 },
    { examined: true },
    { records: [observation, observation], examined: 2 },
    { records: Array(21).fill(observation) },
    { collected_at: '2026-10-25T00:00:01.000001Z' },
    { checked_at: '2026-10-25T00:00:00.999999Z' },
    { next_start: 20 },
    { records: [{ ...observation, band: 'normal' }] },
    { records: [{ ...observation, target: 'https://private.invalid/' }] },
    { records: [{ ...observation, valid_until: '2026-10-25T00:00:01Z' }] },
    { records: [{ ...observation, observed_at: '2026-10-25T00:00:01.0000001Z' }] },
    { records: [{ ...observation, band: 'unknown' }], limited: true },
  ])
    assert.throws(() => certificatePage({ ...page, ...patch }, identifier, 0))
})
test('saved certificate unavailable and empty resource pages remain honest with explicit continuation', () => {
  const unknown = {
    ...page,
    snapshot_id: null,
    collected_at: null,
    verified_snapshot: false,
    records: [],
    examined: 0,
    limited: true,
  }
  assert.equal(certificatePage(unknown, identifier, 0).verified_snapshot, false)
  assert.throws(() => certificatePage({ ...unknown, limited: false }, identifier, 0))
  assert.throws(() => certificatePage({ ...unknown, snapshot_id: page.snapshot_id }, identifier, 0))
  const empty = { ...page, records: [], examined: 20, next_start: 20 }
  assert.equal(certificatePage(empty, identifier, 0).next_start, 20)
  assert.equal(
    certificatePage(
      {
        ...page,
        records: [
          {
            target: 'edge',
            observed_at: null,
            valid_from: null,
            valid_until: null,
            band: 'unknown',
          },
        ],
        limited: true,
      },
      identifier,
      0,
    ).records[0].band,
    'unknown',
  )
  assert.equal(certificatePage({ ...page, start: 280 }, identifier, 280).next_start, -1)
  for (const next_start of [300, 40, 1])
    assert.throws(() => certificatePage({ ...empty, next_start }, identifier, 0))
})
test('certificate reader activates without network and withholds disposed late private evidence', async () => {
  let calls = 0,
    release!: (value: typeof page) => void,
    signal!: AbortSignal
  const controller = new CertificateEvidenceController('account-a', {
    read: async (_context, _id, _start, input) => {
      calls++
      signal = input
      return await new Promise((resolve) => {
        release = resolve
      })
    },
  })
  controller.activate()
  await setImmediate()
  assert.equal(calls, 0)
  const pending = controller.read(identifier)
  await setImmediate()
  assert.equal(controller.snapshot().page, null)
  controller.dispose()
  controller.activate()
  release(page)
  await pending
  assert(signal.aborted)
  assert.equal(controller.snapshot().page, null)
  assert.equal(controller.snapshot().busy, false)
})
test('actual certificate GETs bind account before and after read and keep gateway text private', async (t) => {
  let mode = 'good',
    sessions = 0
  const calls: { path: string; method?: string }[] = []
  t.mock.method(
    globalThis,
    'fetch',
    async (input: string | URL | Request, options?: RequestInit) => {
      const path = String(input)
      calls.push({ path, method: options?.method })
      if (path === '/api/auth/session') {
        sessions++
        return Response.json({
          state: 'authenticated',
          context_id: mode === 'changed' && sessions > 1 ? 'account-b' : 'account-a',
        })
      }
      if (mode === 'gateway')
        return Response.json({ detail: 'private-upstream-marker' }, { status: 503 })
      return Response.json(page)
    },
  )
  await certificateEvidenceApi.read('account-a', identifier, 0, new AbortController().signal)
  assert.deepEqual(
    calls.map((row) => row.path),
    [
      '/api/auth/session',
      '/api/alerts/certificate-evidence/' + identifier + '?start=0',
      '/api/auth/session',
    ],
  )
  assert(calls.every((row) => !row.method || row.method === 'GET'))
  const before = calls.length
  await assert.rejects(
    certificateEvidenceApi.read('account-a', '../other', 0, new AbortController().signal),
  )
  await assert.rejects(
    certificateEvidenceApi.read('account-a', identifier, 1, new AbortController().signal),
  )
  assert.equal(calls.length, before)
  mode = 'changed'
  sessions = 0
  await assert.rejects(
    certificateEvidenceApi.read('account-a', identifier, 0, new AbortController().signal),
    /account changed/,
  )
  mode = 'gateway'
  await assert.rejects(
    certificateEvidenceApi.read('account-a', identifier, 0, new AbortController().signal),
    (error: Error) => {
      assert.doesNotMatch(error.message, /private-upstream-marker/)
      return (error as ConsoleReadError).status === 503
    },
  )
})
test('aborted old certificate401 cannot revoke a new account; current401 revokes once', async (t) => {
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
    pending = certificateEvidenceApi.read('account-a', identifier, 0, abort.signal)
  await setImmediate()
  abort.abort()
  release(Response.json({ detail: 'old-private' }, { status: 401 }))
  await assert.rejects(pending, { name: 'AbortError' })
  assert.deepEqual(events, [])
  const fresh = certificateEvidenceApi.read(
    'account-a',
    identifier,
    0,
    new AbortController().signal,
  )
  await setImmediate()
  release(Response.json({ detail: 'current-private' }, { status: 401 }))
  await assert.rejects(fresh, (error: Error) => {
    assert.doesNotMatch(error.message, /current-private/)
    return (error as ConsoleReadError).status === 401
  })
  assert.deepEqual(events, ['console-session-expired'])
})
