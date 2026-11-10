import assert from 'node:assert/strict'
import { test } from 'node:test'
import { setImmediate } from 'node:timers/promises'
import { JobNoticesController } from '../src/features/alerts/job-notices-controller.ts'
import { jobNoticesApi } from '../src/api/job-notices.ts'
import { parseJobFailure } from '../src/api/job-failures.ts'
import {
  jobNoticePreview,
  jobNoticeResult,
  jobPolicy,
  jobMaintenancePreview,
  jobMaintenanceResult,
  checkedNotice,
} from '../src/api/job-notice-contract.ts'
import { parseMaintenancePreview } from '../src/api/alert-maintenance-contract.ts'
import { ConsoleReadError } from '../src/api/session-read.ts'

const stamp = '2026-10-25T00:00:00Z'
const job = parseJobFailure(
  {
    id: 'a'.repeat(32),
    kind: 'portal_health',
    attempt: 1,
    created_at: stamp,
    started_at: stamp,
    finished_at: stamp,
    trace_evidence: 'missing',
    trace_id: null,
  },
  stamp,
)
const policy = jobPolicy(
  {
    kind: 'portal_health',
    probe: 'job_health',
    revision: 0,
    notice_count: 0,
    last_evaluation: null,
    maintenance: { revision: 0, scheduled_windows: 0, changed_at: null, window: null },
    checked_at: stamp,
  },
  job.kind,
)
const ticket = jobNoticePreview({
  id: 'b'.repeat(32),
  job,
  created_at: stamp,
  expires_at: '2026-10-25T00:02:00Z',
  maintenance_revision: 0,
  maintenance_window_id: null,
  suppressed: false,
  state: 'preview',
  result: null,
})
const result = jobNoticeResult({
  id: ticket.id,
  job,
  evaluated_at: stamp,
  maintenance_revision: 0,
  maintenance_window_id: null,
  suppressed: false,
  inbox: true,
})
const committed = jobNoticePreview({ ...ticket, state: 'applied', result })
const config = jobMaintenancePreview({
  id: 'c'.repeat(32),
  probe: 'job_health',
  revision: 0,
  maintenance_revision: 0,
  action: 'schedule',
  created_at: stamp,
  expires_at: '2026-10-25T00:02:00Z',
  window: {
    id: 'c'.repeat(32),
    starts_at: '2026-10-25T00:01:00Z',
    ends_at: '2026-10-25T00:03:00Z',
    reason: 'planned_work',
    cancelled_at: null,
  },
  state: 'preview',
  result: null,
})
const configResult = jobMaintenanceResult({
  id: config.id,
  probe: 'job_health',
  revision: 0,
  maintenance_revision: 1,
  action: 'schedule',
  changed_at: stamp,
  window: config.window,
})
const choice = {
  action: 'schedule' as const,
  starts_at: config.window.starts_at,
  ends_at: config.window.ends_at,
  reason: config.window.reason,
}
const history = {
  records: [committed],
  start: 0,
  next_start: -1,
  limited: false,
  checked_at: stamp,
}
function adapter() {
  return {
    policy: async () => policy,
    preview: async () => ticket,
    apply: async () => result,
    receipt: async () => committed,
    record: async () => committed,
    history: async () => history,
    maintenancePreview: async () => config,
    maintenanceApply: async () => configResult,
    maintenanceReceipt: async () =>
      jobMaintenancePreview({ ...config, state: 'applied', result: configResult }),
    maintenanceRecord: async () => configResult,
  }
}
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

test('job notice contracts bind source, suppression, exact lifetime and separate maintenance policy family', () => {
  const safe = jobNoticePreview({
    ...committed,
    raw: 'private-marker',
    job: { ...job, raw: 'private-marker' },
    result: { ...result, raw: 'private-marker' },
  })
  assert.doesNotMatch(JSON.stringify(safe), /private-marker|raw/)
  assert.throws(() => parseMaintenancePreview(config), /bounded private record/)
  assert.throws(
    () =>
      jobMaintenancePreview({
        ...config,
        window: {
          ...config.window,
          starts_at: '2026-10-25T00:01:00.000001Z',
          ends_at: '2026-10-25T00:02:00Z',
        },
      }),
    /bounded private record/,
  )
  assert.throws(
    () => jobMaintenancePreview({ ...config, probe: 'portal' }),
    /bounded private record/,
  )
  for (const patch of [
    { suppressed: true },
    { maintenance_window_id: 'd'.repeat(32) },
    { expires_at: '2026-10-25T00:02:00.000001Z' },
    { state: 'applied', result: { ...result, id: 'd'.repeat(32) } },
    { state: 'applied', result: { ...result, inbox: false } },
    { state: 'applied', result: { ...result, evaluated_at: '2026-10-25T00:02:00Z' } },
  ])
    assert.throws(() => jobNoticePreview({ ...ticket, ...patch }), /bounded private record/)
  const shifted = jobNoticePreview({
    ...committed,
    created_at: '2026-10-25T00:00:01Z',
    expires_at: '2026-10-25T00:02:01Z',
    result: { ...result, evaluated_at: '2026-10-25T00:00:01Z' },
  })
  assert.throws(() => checkedNotice(shifted, ticket), /bounded private record/)
  assert.throws(
    () => jobPolicy({ ...policy, probe: 'job_metrics' }, job.kind),
    /bounded private record/,
  )
})

test('notice lost reply consumes consent, refuses replay through missing/expired receipts and resolves exact durable evidence', async () => {
  let writes = 0,
    recordReply = jobNoticePreview({
      ...committed,
      created_at: '2026-10-25T00:00:01Z',
      expires_at: '2026-10-25T00:02:01Z',
      result: { ...result, evaluated_at: '2026-10-25T00:00:01Z' },
    })
  let receiptReply = ticket,
    missing = true
  const api = {
    ...adapter(),
    apply: async () => {
      writes++
      throw new Error('Synthetic lost reply')
    },
    receipt: async () => {
      if (missing) throw new ConsoleReadError(404, 'Receipt unavailable')
      return receiptReply
    },
    record: async () => recordReply,
  }
  const controller = new JobNoticesController('account-a', api)
  controller.select(job)
  await controller.loadPolicy()
  await controller.previewNotice()
  await controller.apply(false)
  assert.equal(writes, 0)
  await controller.apply(true)
  assert.equal(writes, 1)
  assert.equal(controller.snapshot().uncertain, true)
  controller.close()
  controller.select({ ...job, id: 'd'.repeat(32) })
  assert.equal(controller.snapshot().selected?.id, job.id)
  await controller.receipt()
  await controller.apply(true)
  assert.equal(writes, 1)
  missing = false
  receiptReply = { ...ticket, state: 'expired' }
  await controller.receipt()
  assert.equal(controller.snapshot().uncertain, true)
  await controller.recover()
  assert.equal(controller.snapshot().uncertain, true)
  recordReply = committed
  await controller.recover()
  assert.equal(controller.snapshot().uncertain, false)
  assert.equal(controller.snapshot().action?.preview.state, 'applied')
  receiptReply = ticket
  await controller.receipt()
  assert.equal(controller.snapshot().uncertain, false)
  assert.equal(controller.snapshot().action?.preview.state, 'applied')
  await controller.apply(true)
  assert.equal(writes, 1)
})

test('maintenance loss uses its own exact proposal and never restores consent from another result', async () => {
  let writes = 0,
    saved = configResult
  const api = {
    ...adapter(),
    maintenanceApply: async () => {
      writes++
      throw new Error('Synthetic lost config reply')
    },
    maintenanceRecord: async () => saved,
  }
  const controller = new JobNoticesController('account-a', api)
  controller.select(job)
  await controller.loadPolicy()
  await controller.previewMaintenance(choice)
  await controller.apply(true)
  assert.equal(controller.snapshot().uncertain, true)
  saved = { ...configResult, id: 'd'.repeat(32) }
  await controller.recover()
  assert.equal(controller.snapshot().uncertain, true)
  await controller.previewNotice()
  await controller.apply(true)
  assert.equal(writes, 1)
  saved = configResult
  await controller.recover()
  assert.equal(controller.snapshot().uncertain, false)
  assert.equal(controller.snapshot().action?.family, 'maintenance')
  assert.equal(controller.snapshot().action?.preview.state, 'applied')
})

test('status reload invalidates unused consent and a changed candidate preview cannot be applied', async () => {
  let previews = 0
  const api = {
    ...adapter(),
    preview: async () => {
      previews++
      return { ...ticket, job: { ...job, id: 'd'.repeat(32) } }
    },
  }
  const controller = new JobNoticesController('account-a', api)
  controller.select(job)
  await controller.loadPolicy()
  await controller.previewNotice()
  assert.equal(controller.snapshot().action, null)
  assert.equal(previews, 1)
  assert.match(controller.snapshot().error!, /bounded private record/)
  const healthy = new JobNoticesController('account-a', adapter())
  healthy.select(job)
  await healthy.loadPolicy()
  await healthy.previewNotice()
  assert.equal(healthy.snapshot().action?.preview.id, ticket.id)
  await healthy.loadPolicy()
  assert.equal(healthy.snapshot().action, null)
})

test('account disposal aborts pending private records and late success cannot refill a replacement view', async () => {
  let release!: (value: typeof policy) => void, signal!: AbortSignal
  const api = {
    ...adapter(),
    policy: async (_context: string, _kind: typeof job.kind, current: AbortSignal) => {
      signal = current
      return await new Promise<typeof policy>((resolve) => {
        release = resolve
      })
    },
  }
  const controller = new JobNoticesController('account-a', api)
  controller.activate()
  assert.equal(controller.snapshot().policy, null)
  controller.select(job)
  const pending = controller.loadPolicy()
  await setImmediate()
  controller.dispose()
  assert.equal(signal.aborted, true)
  controller.activate()
  controller.select({ ...job, id: 'd'.repeat(32) })
  release(policy)
  await pending
  assert.equal(controller.snapshot().policy, null)
  assert.equal(controller.snapshot().selected?.id, 'd'.repeat(32))
})

test('actual notice API uses fixed CSRF routes and before/after account checks without automatic resend', async (t) => {
  const events: string[] = [],
    calls: { path: string; options?: RequestInit }[] = []
  windowFor(t, events)
  const account = { state: 'authenticated', context_id: 'account-a', csrf_token: 'synthetic-csrf' }
  t.mock.method(
    globalThis,
    'fetch',
    async (input: string | URL | Request, options?: RequestInit) => {
      const path = String(input)
      calls.push({ path, options })
      if (path === '/api/auth/session') return Response.json(account)
      if (path.endsWith('/preview')) return Response.json(ticket)
      if (path.endsWith('/apply')) return Response.json(result)
      return Response.json(committed)
    },
  )
  const signal = new AbortController().signal
  await jobNoticesApi.preview('account-a', job, policy, signal)
  await jobNoticesApi.apply('account-a', ticket.id, signal)
  await jobNoticesApi.record('account-a', ticket.id, signal)
  const posts = calls.filter((call) => call.options?.method === 'POST')
  assert.deepEqual(
    posts.map((call) => call.path),
    ['/api/alerts/job-notices/preview', '/api/alerts/job-notices/apply'],
  )
  assert.equal(new Headers(posts[1].options?.headers).get('X-CSRF-Token'), 'synthetic-csrf')
  assert.deepEqual(JSON.parse(posts[1].options!.body as string), {
    preview_id: ticket.id,
    confirm: true,
  })
  assert.equal(calls.filter((call) => call.path.endsWith('/apply')).length, 1)
  assert(
    calls.filter((call) => call.path.includes('/records/')).every((call) => !call.options?.method),
  )
})

test('notice API withholds a final account change and sanitizes failure details while preserving 401 recovery', async (t) => {
  const events: string[] = []
  windowFor(t, events)
  const account = { state: 'authenticated', context_id: 'account-a', csrf_token: 'synthetic-csrf' }
  let sessions = 0,
    mode: 'changed' | 'unauthorized' = 'changed'
  t.mock.method(globalThis, 'fetch', async (input: string | URL | Request) => {
    if (String(input) === '/api/auth/session') {
      sessions++
      return Response.json(
        mode === 'changed' && sessions > 1 ? { ...account, context_id: 'account-b' } : account,
      )
    }
    return mode === 'changed'
      ? Response.json(committed)
      : Response.json({ detail: 'private-gateway-marker' }, { status: 401 })
  })
  await assert.rejects(
    jobNoticesApi.record('account-a', ticket.id, new AbortController().signal),
    /account changed/,
  )
  mode = 'unauthorized'
  await assert.rejects(
    jobNoticesApi.record('account-a', ticket.id, new AbortController().signal),
    (error: Error) => {
      assert.doesNotMatch(error.message, /private-gateway-marker/)
      assert.equal((error as ConsoleReadError).status, 401)
      return true
    },
  )
  assert.deepEqual(events, ['console-session-expired'])
})

test('notice API refuses unknown policy before requesting and aborted late401 cannot expire a replacement account', async (t) => {
  const events: string[] = []
  windowFor(t, events)
  const account = { state: 'authenticated', context_id: 'account-a', csrf_token: 'synthetic-csrf' }
  let calls = 0,
    release!: (value: Response) => void
  t.mock.method(globalThis, 'fetch', async (input: string | URL | Request) => {
    calls++
    if (String(input) === '/api/auth/session') return Response.json(account)
    return await new Promise<Response>((resolve) => {
      release = resolve
    })
  })
  await assert.rejects(
    jobNoticesApi.policy('account-a', 'unavailable_kind' as never, new AbortController().signal),
    /bounded private record/,
  )
  assert.equal(calls, 0)
  const request = new AbortController(),
    pending = jobNoticesApi.record('account-a', ticket.id, request.signal)
  await setImmediate()
  request.abort()
  release(Response.json({ detail: 'expired old account' }, { status: 401 }))
  await assert.rejects(pending, { name: 'AbortError' })
  assert.deepEqual(events, [])
})
