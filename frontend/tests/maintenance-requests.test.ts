import assert from 'node:assert/strict'
import { test } from 'node:test'
import { setImmediate } from 'node:timers/promises'
import {
  maintenanceRequest,
  maintenanceRequestPage,
  maintenanceRequestsApi,
} from '../src/api/maintenance-requests.ts'
import type { MaintenanceRequestFamily } from '../src/api/maintenance-requests.ts'
import { MaintenanceRequestsController } from '../src/features/alerts/maintenance-requests-controller.ts'
import { AlertsController } from '../src/features/alerts/alerts-controller.ts'
import { JobNoticesController } from '../src/features/alerts/job-notices-controller.ts'
import { maintenanceApi } from '../src/api/alerts.ts'
import { jobNoticesApi } from '../src/api/job-notices.ts'
import { ConsoleReadError } from '../src/api/session-read.ts'
import { authApi } from '../src/api/auth.ts'

const stamp = '2026-10-25T00:00:00Z'
const families: MaintenanceRequestFamily[] = ['maintenance', 'job_maintenance']
function fixture(family: MaintenanceRequestFamily, known = false, cancel = false) {
  const proposal = {
    id: 'a'.repeat(32),
    probe: family === 'maintenance' ? 'portal' : 'job_health',
    revision: 0,
    maintenance_revision: cancel ? 199 : 0,
    action: cancel ? 'cancel' : 'schedule',
    created_at: stamp,
    expires_at: '2026-10-25T00:02:00Z',
    state: 'preview',
    result: null,
    window: {
      id: (cancel ? 'b' : 'a').repeat(32),
      starts_at: '2026-10-25T00:01:00Z',
      ends_at: '2026-10-25T00:03:00Z',
      reason: 'planned_work',
      cancelled_at: null,
    },
  }
  const outcome = known
    ? {
        id: proposal.id,
        probe: proposal.probe,
        revision: 0,
        maintenance_revision: proposal.maintenance_revision + 1,
        action: proposal.action,
        changed_at: '2026-10-25T00:00:01Z',
        window: { ...proposal.window, cancelled_at: cancel ? '2026-10-25T00:00:01Z' : null },
      }
    : null
  return maintenanceRequest(
    { id: proposal.id, family, requested_at: stamp, proposal, outcome, limited: false },
    family,
  )
}
function page(family: MaintenanceRequestFamily) {
  return {
    family,
    records: [fixture(family)],
    start: 0,
    next_start: -1,
    limited: false,
    checked_at: '2026-10-25T00:00:02Z',
  }
}

for (const family of families) {
  test(
    family + ' projects exact request and result without untrusted fields or rounded times',
    () => {
      const unknown = fixture(family),
        known = fixture(family, true)
      const safe = maintenanceRequest(
        {
          ...known,
          raw: 'private-marker',
          proposal: { ...known.proposal, raw: 'private-marker' },
          outcome: { ...known.outcome, raw: 'private-marker' },
        },
        family,
      )
      assert.doesNotMatch(JSON.stringify(safe), /raw|private-marker/)
      assert.equal(fixture(family, true, true).outcome?.maintenance_revision, 200)
      for (const patch of [
        { family: family === 'maintenance' ? 'job_maintenance' : 'maintenance' },
        { id: 'f'.repeat(32) },
        { requested_at: unknown.proposal.expires_at },
        { limited: 'false' },
        { requested_at: '2026-10-24T23:59:59.999999Z' },
        { outcome: known.outcome, limited: true },
        { proposal: { ...unknown.proposal, state: 'expired' } },
        { proposal: { ...unknown.proposal, expires_at: '2026-10-25T00:02:00.000001Z' } },
        {
          proposal: {
            ...unknown.proposal,
            window: { ...unknown.proposal.window, ends_at: '2026-10-25T00:01:59.999999Z' },
          },
        },
        { requested_at: '2026-10-25T00:00:01.000001Z', outcome: known.outcome },
        { outcome: { ...known.outcome, maintenance_revision: 2 } },
        { outcome: { ...known.outcome, changed_at: '2026-10-25T00:02:00Z' } },
        { outcome: { ...known.outcome, window: { ...known.outcome!.window, reason: 'upgrade' } } },
      ])
        assert.throws(
          () => maintenanceRequest({ ...unknown, ...patch }, family),
          /bounded private record/,
        )
    },
  )
  test(
    family + ' pages preserve empty continuation and reject scope order and future mismatches',
    () => {
      assert.equal(
        maintenanceRequestPage(
          { ...page(family), records: [], limited: true, next_start: 20 },
          family,
          0,
        ).next_start,
        20,
      )
      for (const patch of [
        { family: 'other' },
        { start: 20 },
        { next_start: 40 },
        { records: [fixture(family), fixture(family)] },
        { records: [], next_start: 20, limited: false },
        { records: [{ ...fixture(family), limited: true }], limited: false },
        { checked_at: '2026-10-24T23:59:59Z' },
      ])
        assert.throws(() => maintenanceRequestPage({ ...page(family), ...patch }, family, 0))
    },
  )
}
test('endpoint restoration makes Unknown locked, preserves known outcomes and rejects other references', async () => {
  let writes = 0
  const unknown = fixture('maintenance'),
    known = fixture('maintenance', true)
  assert.equal(known.family, 'maintenance')
  const api = {
    ...maintenanceApi,
    apply: async () => {
      writes++
      throw Error('must not send')
    },
    receipt: async () => {
      throw new ConsoleReadError(404, 'missing')
    },
  }
  const controller = new AlertsController('account-a', undefined, undefined, api)
  assert.equal(controller.restoreMaintenanceRequest(unknown), true)
  assert.equal(controller.snapshot().uncertain, true)
  await controller.applyMaintenance()
  await controller.maintenanceReceipt()
  assert.equal(writes, 0)
  assert.equal(controller.snapshot().uncertain, true)
  const before = controller.snapshot()
  assert.equal(controller.restoreMaintenanceRequest(fixture('job_maintenance')), false)
  assert.equal(
    controller.restoreMaintenanceRequest({
      ...unknown,
      proposal: {
        ...unknown.proposal,
        window: { ...unknown.proposal.window, reason: 'upgrade' },
      },
    }),
    false,
  )
  assert.equal(controller.snapshot(), before)
  assert.equal(controller.restoreMaintenanceRequest(known), true)
  assert.equal(controller.snapshot().maintenance?.state, 'applied')
  assert.equal(controller.restoreMaintenanceRequest(unknown), false)
  assert.equal(
    controller.restoreMaintenanceRequest({
      ...known,
      outcome: known.outcome && { ...known.outcome, changed_at: '2026-10-25T00:00:02Z' },
    }),
    false,
  )
  controller.dispose()
  assert.equal(controller.restoreMaintenanceRequest(known), false)
})
test('job maintenance restoration works without retained source and never resends or regresses', async () => {
  let writes = 0
  const api = {
    ...jobNoticesApi,
    maintenanceApply: async () => {
      writes++
      throw Error('must not send')
    },
  }
  const controller = new JobNoticesController('account-a', api)
  const unknown = fixture('job_maintenance'),
    known = fixture('job_maintenance', true, true)
  assert.equal(controller.restoreMaintenanceRequest(known), true)
  assert.equal(controller.snapshot().selected, null)
  assert.equal(controller.snapshot().action?.preview.state, 'applied')
  assert.equal(controller.restoreMaintenanceRequest({ ...known, outcome: null }), false)
  controller.close()
  assert.equal(controller.restoreMaintenanceRequest(unknown), true)
  await controller.apply(true)
  assert.equal(writes, 0)
  assert.equal(controller.snapshot().uncertain, true)
  assert.equal(controller.restoreMaintenanceRequest(fixture('maintenance')), false)
  controller.dispose()
  assert.equal(controller.restoreMaintenanceRequest(unknown), false)
})
test('picker has no mount read and withholds late replies after account replacement', async () => {
  let reads = 0,
    release!: (value: ReturnType<typeof fixture>) => void,
    signal!: AbortSignal
  const controller = new MaintenanceRequestsController('account-a', 'maintenance', {
    page: async () => {
      reads++
      return page('maintenance')
    },
    record: async (_context, _family, _id, supplied) => {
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
  assert.equal(reads, 1)
  const pending = controller.inspect('a'.repeat(32))
  await setImmediate()
  controller.dispose()
  controller.activate()
  release(fixture('maintenance'))
  await pending
  assert.equal(signal.aborted, true)
  assert.equal(controller.snapshot().record, null)
  assert.equal(controller.snapshot().page, null)
})
test('actual fixed maintenance GETs enforce family account safe failures and no writes', async (t) => {
  const account = { state: 'authenticated', context_id: 'account-a' }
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
        return Response.json(
          mode === 'changed' && sessions > 1 ? { ...account, context_id: 'account-b' } : account,
        )
      }
      if (mode === 'gateway')
        return Response.json({ detail: 'private-gateway-marker' }, { status: 503 })
      const family = path.includes('/job-notices/') ? 'job_maintenance' : 'maintenance'
      return Response.json(path.includes('?') ? page(family) : fixture(family))
    },
  )
  for (const family of families) {
    await maintenanceRequestsApi.page('account-a', family, 0, new AbortController().signal)
    await maintenanceRequestsApi.record(
      'account-a',
      family,
      'a'.repeat(32),
      new AbortController().signal,
    )
  }
  assert.deepEqual(
    calls.filter((call) => call.path !== '/api/auth/session').map((call) => call.path),
    [
      '/api/alerts/maintenance/requests?start=0',
      '/api/alerts/maintenance/requests/' + 'a'.repeat(32),
      '/api/alerts/job-notices/maintenance/requests?start=0',
      '/api/alerts/job-notices/maintenance/requests/' + 'a'.repeat(32),
    ],
  )
  assert(calls.every((call) => !call.options?.method || call.options.method === 'GET'))
  const before = calls.length
  await assert.rejects(
    maintenanceRequestsApi.page('account-a', 'maintenance', 1, new AbortController().signal),
  )
  await assert.rejects(
    maintenanceRequestsApi.record(
      'account-a',
      'maintenance',
      '../other',
      new AbortController().signal,
    ),
  )
  assert.equal(calls.length, before)
  mode = 'changed'
  sessions = 0
  await assert.rejects(
    maintenanceRequestsApi.record(
      'account-a',
      'maintenance',
      'a'.repeat(32),
      new AbortController().signal,
    ),
    /account changed/,
  )
  mode = 'gateway'
  await assert.rejects(
    maintenanceRequestsApi.record(
      'account-a',
      'maintenance',
      'a'.repeat(32),
      new AbortController().signal,
    ),
    (error: Error) => {
      assert.doesNotMatch(error.message, /private-gateway-marker/)
      return (error as ConsoleReadError).status === 503
    },
  )
})
test('upstream context messages remain private and aborted late401 cannot revoke a new account', async (t) => {
  const mocked = t.mock.method(authApi, 'session', async () => {
    throw Error('The signed-in account changed. private-marker')
  })
  await assert.rejects(
    maintenanceRequestsApi.record(
      'account-a',
      'maintenance',
      'a'.repeat(32),
      new AbortController().signal,
    ),
    (error: Error) => {
      assert.doesNotMatch(error.message, /private-marker|account changed/)
      return true
    },
  )
  mocked.mock.restore()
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
    pending = maintenanceRequestsApi.record(
      'account-a',
      'maintenance',
      'a'.repeat(32),
      abort.signal,
    )
  await setImmediate()
  abort.abort()
  release(Response.json({ detail: 'private-old-session' }, { status: 401 }))
  await assert.rejects(pending, { name: 'AbortError' })
  assert.deepEqual(events, [])
  const fresh = maintenanceRequestsApi.record(
    'account-a',
    'maintenance',
    'a'.repeat(32),
    new AbortController().signal,
  )
  await setImmediate()
  release(Response.json({ detail: 'private-current-session' }, { status: 401 }))
  await assert.rejects(fresh, (error: Error) => {
    assert.doesNotMatch(error.message, /private-current-session/)
    return (error as ConsoleReadError).status === 401
  })
  assert.deepEqual(events, ['console-session-expired'])
})
