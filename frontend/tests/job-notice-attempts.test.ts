import assert from 'node:assert/strict'
import { test } from 'node:test'
import { setImmediate } from 'node:timers/promises'
import { jobNoticeAttempt, jobAttemptHistory } from '../src/api/job-attempts.ts'
import { jobNoticePreview } from '../src/api/job-notice-contract.ts'
import { JobNoticesController } from '../src/features/alerts/job-notices-controller.ts'
import { jobNoticesApi } from '../src/api/job-notices.ts'
import { ConsoleReadError } from '../src/api/session-read.ts'

const stamp = '2026-10-25T00:00:00Z'
const proposal = jobNoticePreview({
  id: 'a'.repeat(32),
  job: {
    id: 'b'.repeat(32),
    kind: 'portal_health',
    attempt: 1,
    created_at: stamp,
    started_at: stamp,
    finished_at: stamp,
    trace_id: null,
    trace_evidence: 'missing',
  },
  maintenance_revision: 0,
  maintenance_window_id: null,
  suppressed: false,
  created_at: stamp,
  expires_at: '2026-10-25T00:02:00Z',
  state: 'preview',
  result: null,
})
const unknown = jobNoticeAttempt({
  id: proposal.id,
  requested_at: stamp,
  proposal,
  outcome: null,
  limited: false,
})
const outcome = jobNoticePreview({
  ...proposal,
  state: 'applied',
  result: {
    id: proposal.id,
    job: proposal.job,
    evaluated_at: '2026-10-25T00:00:01Z',
    maintenance_revision: 0,
    maintenance_window_id: null,
    suppressed: false,
    inbox: true,
  },
})
const known = jobNoticeAttempt({ ...unknown, outcome })
const page = {
  records: [unknown],
  start: 0,
  next_start: -1,
  limited: false,
  checked_at: stamp,
}

test('request projection binds original lifetime, strict outcome and uncertainty without leaking extras', () => {
  const safe = jobNoticeAttempt({
    ...unknown,
    raw: 'private-marker',
    proposal: {
      ...proposal,
      raw: 'private-marker',
      job: { ...proposal.job, raw: 'private-marker' },
    },
  })
  assert.doesNotMatch(JSON.stringify(safe), /private-marker|raw/)
  assert.equal(safe.outcome, null)
  for (const patch of [
    { id: 'c'.repeat(32) },
    { requested_at: proposal.expires_at },
    { requested_at: '2026-10-24T23:59:59.999999Z' },
    { limited: 'false' },
    { proposal: outcome },
    { outcome: { ...outcome, id: 'c'.repeat(32) } },
    { outcome, limited: true },
    { outcome: { ...outcome, suppressed: true } },
  ])
    assert.throws(() => jobNoticeAttempt({ ...unknown, ...patch }), /bounded private record/)
  const shifted = {
    ...outcome,
    created_at: '2026-10-25T00:00:01Z',
    expires_at: '2026-10-25T00:02:01Z',
  }
  assert.throws(() => jobNoticeAttempt({ ...unknown, outcome: shifted }), /bounded private record/)
  assert.equal(jobNoticeAttempt(known).outcome?.state, 'applied')
})

test('request pages allow empty limited continuation but refuse unbound positions, duplicates and future evidence', () => {
  const empty = jobAttemptHistory({ ...page, records: [], limited: true, next_start: 20 }, 0)
  assert.equal(empty.next_start, 20)
  for (const patch of [
    { start: 20 },
    { records: [unknown, unknown] },
    { records: [], limited: false, next_start: 20 },
    { records: [{ ...unknown, requested_at: '2026-10-25T00:00:00.000001Z' }] },
    { records: [{ ...unknown, limited: true }], limited: false },
    { next_start: 40 },
  ])
    assert.throws(() => jobAttemptHistory({ ...page, ...patch }, 0), /bounded private record/)
})

test('restoring an earlier unknown request never fetches or reapplies and missing receipts cannot unlock it', async () => {
  let writes = 0,
    reads = 0
  const api = {
    ...jobNoticesApi,
    apply: async () => {
      writes++
      return outcome.result!
    },
    receipt: async () => {
      reads++
      throw new ConsoleReadError(404, 'Receipt unavailable')
    },
    record: async () => outcome,
  }
  const controller = new JobNoticesController('account-a', api)
  controller.restoreAttempt(unknown)
  assert.equal(reads, 0)
  assert.equal(controller.snapshot().uncertain, true)
  assert.equal(controller.snapshot().selected?.id, proposal.job.id)
  await controller.apply(true)
  controller.close()
  controller.select({ ...proposal.job, id: 'c'.repeat(32) })
  assert.equal(controller.snapshot().action?.preview.id, proposal.id)
  assert.equal(controller.snapshot().selected?.id, proposal.job.id)
  assert.equal(writes, 0)
  await controller.receipt()
  assert.equal(controller.snapshot().uncertain, true)
  await controller.recover()
  assert.equal(controller.snapshot().uncertain, false)
  assert.equal(controller.snapshot().action?.preview.state, 'applied')
  controller.restoreAttempt(unknown)
  assert.equal(controller.snapshot().action?.preview.state, 'applied')
  assert.equal(controller.snapshot().uncertain, false)
  assert.equal(writes, 0)
})

test('another request cannot replace a currently unresolved reference and exact positive restoration remains read-only', () => {
  const controller = new JobNoticesController('account-a')
  controller.restoreAttempt(unknown)
  const other = jobNoticeAttempt({
    ...unknown,
    id: 'c'.repeat(32),
    proposal: { ...proposal, id: 'c'.repeat(32) },
  })
  controller.restoreAttempt(other)
  assert.equal(controller.snapshot().action?.preview.id, proposal.id)
  const replacement = new JobNoticesController('account-a')
  replacement.restoreAttempt(known)
  assert.equal(replacement.snapshot().action?.preview.state, 'applied')
  assert.equal(replacement.snapshot().uncertain, false)
})

test('request picker uses explicit reads and account disposal withholds late records', async () => {
  let release!: (value: typeof unknown) => void,
    observed!: AbortSignal,
    reads = 0
  const api = {
    ...jobNoticesApi,
    attempts: async () => {
      reads++
      return page
    },
    attempt: async (_context: string, _id: string, signal: AbortSignal) => {
      observed = signal
      return await new Promise<typeof unknown>((resolve) => {
        release = resolve
      })
    },
  }
  const controller = new JobNoticesController('account-a', api)
  controller.activate()
  assert.equal(reads, 0)
  await controller.attempts()
  assert.equal(controller.snapshot().attempts?.records[0].id, proposal.id)
  const pending = controller.inspectAttempt(proposal.id)
  await setImmediate()
  controller.dispose()
  controller.activate()
  assert.equal(observed.aborted, true)
  release(unknown)
  await pending
  assert.equal(controller.snapshot().inspectedAttempt, null)
  assert.equal(controller.snapshot().attempts, null)
})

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

test('actual request API has fixed owner-only GETs, safe failures and final account verification', async (t) => {
  const calls: { path: string; options?: RequestInit }[] = [],
    events: string[] = []
  windowFor(t, events)
  const account = { state: 'authenticated', context_id: 'account-a' }
  let mode: 'read' | 'changed' | 'failed' = 'read',
    sessions = 0
  t.mock.method(
    globalThis,
    'fetch',
    async (input: string | URL | Request, options?: RequestInit) => {
      const path = String(input)
      calls.push({ path, options })
      if (path === '/api/auth/session') {
        sessions++
        return Response.json(
          mode === 'changed' && sessions > 1 ? { ...account, context_id: 'account-b' } : account,
        )
      }
      if (mode === 'failed')
        return Response.json({ detail: 'private-gateway-marker' }, { status: 401 })
      return Response.json(path.includes('?') ? page : unknown)
    },
  )
  await jobNoticesApi.attempts('account-a', 0, new AbortController().signal)
  await jobNoticesApi.attempt('account-a', proposal.id, new AbortController().signal)
  assert.deepEqual(
    calls.filter((call) => call.path.includes('/attempts')).map((call) => call.path),
    ['/api/alerts/job-notices/attempts?start=0', '/api/alerts/job-notices/attempts/' + proposal.id],
  )
  assert(calls.every((call) => !call.options?.method || call.options.method === 'GET'))
  const before = calls.length
  await assert.rejects(
    jobNoticesApi.attempts('account-a', 1, new AbortController().signal),
    /bounded private record/,
  )
  assert.equal(calls.length, before)
  mode = 'changed'
  sessions = 0
  await assert.rejects(
    jobNoticesApi.attempt('account-a', proposal.id, new AbortController().signal),
    /account changed/,
  )
  mode = 'failed'
  sessions = 0
  await assert.rejects(
    jobNoticesApi.attempt('account-a', proposal.id, new AbortController().signal),
    (error: Error) => {
      assert.doesNotMatch(error.message, /private-gateway-marker/)
      return (error as ConsoleReadError).status === 401
    },
  )
  assert.deepEqual(events, ['console-session-expired'])
})

test('nonblocking request history reaches the last bounded page while keeping the separate notice-history bound', async (t) => {
  const last = { ...page, records: [], start: 1240, next_start: -1 }
  assert.equal(jobAttemptHistory(last, 1240).start, 1240)
  for (const start of [1250, 1260, 1241, -20])
    assert.throws(() => jobAttemptHistory({ ...last, start }, start), /bounded private record/)
  const events: string[] = []
  windowFor(t, events)
  const calls: string[] = []
  t.mock.method(globalThis, 'fetch', async (input: string | URL | Request) => {
    const path = String(input)
    calls.push(path)
    return Response.json(
      path === '/api/auth/session' ? { state: 'authenticated', context_id: 'account-a' } : last,
    )
  })
  assert.equal(
    (await jobNoticesApi.attempts('account-a', 1240, new AbortController().signal)).start,
    1240,
  )
  assert(calls.includes('/api/alerts/job-notices/attempts?start=1240'))
  const before = calls.length
  await assert.rejects(
    jobNoticesApi.attempts('account-a', 1260, new AbortController().signal),
    /bounded private record/,
  )
  await assert.rejects(
    jobNoticesApi.history('account-a', 1100, new AbortController().signal),
    /bounded private record/,
  )
  assert.equal(calls.length, before)
})
