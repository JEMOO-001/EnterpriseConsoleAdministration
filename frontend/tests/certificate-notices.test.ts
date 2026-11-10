import assert from 'node:assert/strict'
import { test } from 'node:test'
import { parseMaintenanceResult } from '../src/api/alert-maintenance-contract.ts'
import { setImmediate } from 'node:timers/promises'
import {
  certSource,
  certPreview,
  certResult,
  certPolicy,
  certRequest,
  certMaintenancePreview,
  certMaintenanceRequest,
  certPage,
  checkedCert,
} from '../src/api/certificate-notice-contract.ts'
import { certificateNoticesApi } from '../src/api/certificate-notices.ts'
import { CertificateNoticesController } from '../src/features/alerts/certificate-notices-controller.ts'
import { ConsoleReadError } from '../src/api/session-read.ts'
import { authApi } from '../src/api/auth.ts'

test('maintenance accepts a valid saved change one microsecond before the original window closes', () => {
  const value = {
    id: 'a'.repeat(32),
    probe: 'cert_expiry',
    revision: 0,
    maintenance_revision: 1,
    action: 'schedule',
    changed_at: '2026-10-25T00:01:00.000000Z',
    window: {
      id: 'a'.repeat(32),
      starts_at: '2026-10-25T00:00:00.000001Z',
      ends_at: '2026-10-25T00:01:00.000001Z',
      reason: 'planned_work',
      cancelled_at: null,
    },
  }
  assert.doesNotThrow(() =>
    parseMaintenanceResult(value, (value) => {
      assert.equal(value, 'cert_expiry')
      return 'cert_expiry'
    }),
  )
})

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

const source = certSource({
  job_id: 'b'.repeat(32),
  snapshot_id: 'c'.repeat(32),
  collected_at: '2026-10-25T00:00:00Z',
  evidence: {
    target: 'edge',
    observed_at: '2026-10-25T00:00:01Z',
    valid_from: '2026-10-24T00:00:00Z',
    valid_until: '2026-10-31T00:00:01Z',
    band: 'critical',
  },
  threshold: 'critical',
})
const original = certPreview({
  id: 'a'.repeat(32),
  revision: 0,
  source,
  maintenance_revision: 0,
  maintenance_window_id: null,
  suppressed: false,
  created_at: '2026-10-25T00:00:02Z',
  expires_at: '2026-10-25T00:02:02Z',
  state: 'preview',
  result: null,
})
const result = certResult({
  id: original.id,
  revision: 1,
  source,
  evaluated_at: '2026-10-25T00:00:03Z',
  maintenance_revision: 0,
  maintenance_window_id: null,
  suppressed: false,
  inbox: true,
})
const positive = certPreview({ ...original, state: 'applied', result })
const policy = certPolicy({
  probe: 'cert_expiry',
  revision: 0,
  last_evaluation: null,
  maintenance: { revision: 0, scheduled_windows: 0, window: null, changed_at: null },
  checked_at: original.created_at,
})
const unknown = certRequest({
  id: original.id,
  requested_at: original.created_at,
  proposal: original,
  outcome: null,
  limited: false,
})
const maintenance = certMaintenancePreview({
  id: 'd'.repeat(32),
  probe: 'cert_expiry',
  revision: 0,
  maintenance_revision: 0,
  action: 'schedule',
  created_at: original.created_at,
  expires_at: original.expires_at,
  state: 'preview',
  result: null,
  window: {
    id: 'd'.repeat(32),
    starts_at: original.created_at,
    ends_at: original.expires_at,
    reason: 'planned_work',
    cancelled_at: null,
  },
})
const maintenanceResult = {
  id: maintenance.id,
  probe: 'cert_expiry',
  revision: 0,
  maintenance_revision: 1,
  action: 'schedule',
  changed_at: result.evaluated_at,
  window: maintenance.window,
}
const maintenanceRequest = certMaintenanceRequest({
  id: maintenance.id,
  family: 'cert_maintenance',
  requested_at: maintenance.created_at,
  proposal: maintenance,
  outcome: null,
  limited: false,
})
const page = {
  records: [unknown],
  start: 0,
  next_start: -1,
  limited: false,
  checked_at: '2026-10-25T00:00:04Z',
}

test('certificate notice thresholds and freshness bind exact original times and discard private fields', () => {
  for (const [valid_until, threshold, band] of [
    ['2026-11-01T00:00:00.999999Z', 'critical', 'critical'],
    ['2026-11-01T00:00:01Z', 'elevated', 'warning'],
    ['2026-11-08T00:00:00.999999Z', 'elevated', 'warning'],
    ['2026-11-08T00:00:01Z', 'warning', 'warning'],
  ])
    assert.equal(
      certSource({ ...source, threshold, evidence: { ...source.evidence, valid_until, band } })
        .threshold,
      threshold,
    )
  assert.throws(() =>
    certSource({
      ...source,
      threshold: 'warning',
      evidence: { ...source.evidence, band: 'normal', valid_until: '2026-11-24T00:00:01Z' },
    }),
  )
  const edge = {
    ...original,
    created_at: '2026-10-25T00:30:01Z',
    expires_at: '2026-10-25T00:32:01Z',
  }
  assert.equal(certPreview(edge).created_at, edge.created_at)
  assert.throws(() =>
    certPreview({
      ...edge,
      created_at: '2026-10-25T00:30:01.000001Z',
      expires_at: '2026-10-25T00:32:01.000001Z',
    }),
  )
  const safe = certPreview({
    ...original,
    raw: 'private-marker',
    source: {
      ...source,
      destination: 'private-marker',
      evidence: { ...source.evidence, raw: 'private-marker' },
    },
  })
  assert.doesNotMatch(JSON.stringify(safe), /private-marker|destination|raw/)
  for (const patch of [
    { revision: 1100 },
    { suppressed: true },
    { expires_at: '2026-10-25T00:02:02.000001Z' },
    { source: { ...source, threshold: 'warning' } },
    { result },
    { state: 'applied', result: { ...result, id: 'f'.repeat(32) } },
    { state: 'applied', result: { ...result, revision: 2 } },
    {
      state: 'applied',
      result: {
        ...result,
        source: { ...source, evidence: { ...source.evidence, target: 'other' } },
      },
    },
    {
      state: 'applied',
      result: { ...result, maintenance_window_id: 'f'.repeat(32), suppressed: true, inbox: false },
    },
    { state: 'applied', result: { ...result, evaluated_at: original.expires_at } },
  ])
    assert.throws(() => certPreview({ ...original, ...patch }))
  assert.throws(() => checkedCert(original, positive))
  assert.throws(() =>
    checkedCert(
      certPreview({ ...positive, result: { ...result, evaluated_at: '2026-10-25T00:00:04Z' } }),
      positive,
    ),
  )
})
test('recorded originals refuse mismatched positive links and retain empty limited continuation', () => {
  assert.equal(certRequest({ ...unknown, outcome: result }).outcome!.id, original.id)
  for (const patch of [
    { id: 'f'.repeat(32) },
    { requested_at: original.expires_at },
    { proposal: { ...original, state: 'expired' } },
    { limited: true, outcome: result },
    { outcome: { ...result, source: { ...source, job_id: 'f'.repeat(32) } } },
    { requested_at: '2026-10-25T00:00:03.000001Z', outcome: result },
  ])
    assert.throws(() => certRequest({ ...unknown, ...patch }))
  assert.equal(
    certPage(
      { ...page, records: [], next_start: 20, limited: true },
      0,
      120,
      certRequest,
      (r) => r.requested_at,
    ).next_start,
    20,
  )
  assert.throws(() =>
    certPage({ ...page, records: [], next_start: 20 }, 0, 120, certRequest, (r) => r.requested_at),
  )
  assert.throws(() =>
    certPage({ ...page, records: [unknown, unknown] }, 0, 120, certRequest, (r) => r.requested_at),
  )
  assert.throws(() => certMaintenanceRequest({ ...maintenanceRequest, family: 'job_maintenance' }))
  assert.throws(() =>
    certMaintenanceRequest({
      ...maintenanceRequest,
      outcome: { ...maintenanceResult, id: 'f'.repeat(32) },
    }),
  )
})
test('notice consent dispatches once, unknown remains locked and exact durable proof cannot regress', async () => {
  let posts = 0,
    mode = 'lost',
    reads = 0
  const controller = new CertificateNoticesController('account-a', {
    ...certificateNoticesApi,
    policy: async () => policy,
    preview: async () => original,
    apply: async () => {
      posts++
      throw Error('private-upstream-marker')
    },
    receipt: async () => {
      reads++
      return certPreview({ ...original, state: 'expired' })
    },
    record: async () =>
      mode === 'changed'
        ? certPreview({ ...positive, result: { ...result, evaluated_at: '2026-10-25T00:00:04Z' } })
        : positive,
  })
  controller.activate()
  await setImmediate()
  assert.equal(reads + posts, 0)
  assert(controller.select(source.job_id, 'edge'))
  await controller.loadPolicy()
  controller.clearSelection()
  assert.equal(controller.snapshot().selection, null)
  assert.equal(controller.snapshot().policy, null)
  assert(controller.select(source.job_id, 'edge'))
  await controller.loadPolicy()
  await controller.previewNotice()
  await controller.apply(false)
  assert.equal(posts, 0)
  await controller.apply(true)
  assert.equal(posts, 1)
  assert(controller.snapshot().uncertain)
  assert.doesNotMatch(controller.snapshot().error!, /private-upstream-marker/)
  await controller.apply(true)
  controller.close()
  assert.equal(posts, 1)
  assert(controller.snapshot().action)
  await controller.recheck()
  assert(controller.snapshot().uncertain)
  assert.equal(
    controller.restore({
      ...unknown,
      id: 'f'.repeat(32),
      proposal: { ...original, id: 'f'.repeat(32) },
    }),
    false,
  )
  mode = 'known'
  await controller.recheck(true)
  assert.equal(controller.snapshot().uncertain, false)
  assert.deepEqual(controller.snapshot().action!.preview.result, result)
  mode = 'changed'
  await controller.recheck(true)
  assert.deepEqual(controller.snapshot().action!.preview.result, result)
  assert.equal(controller.restore(unknown), false)
  assert.equal(controller.restoreSaved(positive), true)
})
test('maintenance at notice capacity100 still previews and saves the reserved last cancellation', async () => {
  const window = {
    ...maintenance.window,
    starts_at: '2026-10-25T00:00:00Z',
    ends_at: '2026-10-25T00:03:00Z',
  }
  const full = certPolicy({
    ...policy,
    revision: 100,
    last_evaluation: { ...result, revision: 100 },
    checked_at: '2026-10-25T00:00:04Z',
    maintenance: {
      revision: 199,
      scheduled_windows: 100,
      window,
      changed_at: '2026-10-25T00:00:01Z',
    },
  })
  const cancel = certMaintenancePreview({
    ...maintenance,
    id: 'e'.repeat(32),
    revision: 100,
    maintenance_revision: 199,
    action: 'cancel',
    created_at: '2026-10-25T00:00:05Z',
    expires_at: '2026-10-25T00:02:05Z',
    window,
  })
  const final = {
    id: cancel.id,
    probe: 'cert_expiry' as const,
    revision: 100,
    maintenance_revision: 200,
    action: 'cancel' as const,
    changed_at: '2026-10-25T00:00:06Z',
    window: { ...window, cancelled_at: '2026-10-25T00:00:06Z' },
  }
  let posts = 0
  const controller = new CertificateNoticesController('account-a', {
    ...certificateNoticesApi,
    policy: async () => full,
    maintenancePreview: async () => cancel,
    maintenanceApply: async () => {
      posts++
      return final
    },
  })
  controller.activate()
  await controller.loadPolicy()
  await controller.previewMaintenance({ action: 'cancel', window_id: window.id })
  await controller.apply(true)
  assert.equal(posts, 1)
  assert.equal(controller.snapshot().uncertain, false)
  assert.deepEqual(controller.snapshot().action!.preview.result, final)
})
test('manual notice and maintenance restoration sends nothing and disposed pending reads stay withheld', async () => {
  let calls = 0,
    release!: (value: typeof policy) => void,
    signal!: AbortSignal
  const controller = new CertificateNoticesController('account-a', {
    ...certificateNoticesApi,
    policy: async (_context, input) => {
      calls++
      signal = input
      return await new Promise((resolve) => {
        release = resolve
      })
    },
  })
  controller.activate()
  assert(controller.restore(unknown))
  assert(controller.snapshot().uncertain)
  assert.equal(calls, 0)
  assert.equal(controller.restore(maintenanceRequest), false)
  assert.equal(controller.restoreSaved(positive), true)
  controller.close()
  assert(controller.restore(maintenanceRequest))
  assert.equal(calls, 0)
  controller.dispose()
  controller.activate()
  const pending = controller.loadPolicy()
  await setImmediate()
  controller.dispose()
  controller.activate()
  release(policy)
  await pending
  assert(signal.aborted)
  assert.equal(controller.snapshot().policy, null)
  assert.equal(controller.snapshot().action, null)
})
test('actual certificate routes are fixed, CSRF bound, account checked and never auto-retried', async (t) => {
  const events: string[] = []
  windowFor(t, events)
  const calls: { path: string; options?: RequestInit }[] = [],
    root = '/api/alerts/certificate-notices'
  let mode = 'good',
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
          csrf_token: 'synthetic-csrf',
        })
      }
      if (mode === 'gateway')
        return Response.json({ detail: 'private-upstream-marker' }, { status: 503 })
      if (path.endsWith('/policy')) return Response.json(policy)
      if (path.includes('/maintenance/requests'))
        return Response.json(
          path.includes('?')
            ? { ...page, family: 'cert_maintenance', records: [maintenanceRequest] }
            : maintenanceRequest,
        )
      if (path.includes('/maintenance/preview') || path.includes('/maintenance/previews/'))
        return Response.json(maintenance)
      if (path.includes('/maintenance/apply') || path.includes('/maintenance/records/'))
        return Response.json(maintenanceResult)
      if (path.includes('/requests')) return Response.json(path.includes('?') ? page : unknown)
      if (path.endsWith('/history?start=0')) return Response.json({ ...page, records: [positive] })
      if (path.includes('/records/')) return Response.json(positive)
      if (path.endsWith('/apply')) return Response.json(result)
      return Response.json(original)
    },
  )
  await certificateNoticesApi.policy('account-a', new AbortController().signal)
  await certificateNoticesApi.preview(
    'account-a',
    source.job_id,
    'edge',
    policy,
    new AbortController().signal,
  )
  await certificateNoticesApi.apply('account-a', original.id, new AbortController().signal)
  await certificateNoticesApi.receipt('account-a', original.id, new AbortController().signal)
  await certificateNoticesApi.record('account-a', original.id, new AbortController().signal)
  await certificateNoticesApi.history('account-a', 0, new AbortController().signal)
  await certificateNoticesApi.requests('account-a', 0, new AbortController().signal)
  await certificateNoticesApi.request('account-a', original.id, new AbortController().signal)
  await certificateNoticesApi.maintenancePreview(
    'account-a',
    policy,
    {
      action: 'schedule',
      starts_at: maintenance.window.starts_at,
      ends_at: maintenance.window.ends_at,
      reason: 'planned_work',
    },
    new AbortController().signal,
  )
  await certificateNoticesApi.maintenanceApply(
    'account-a',
    maintenance.id,
    new AbortController().signal,
  )
  await certificateNoticesApi.maintenanceReceipt(
    'account-a',
    maintenance.id,
    new AbortController().signal,
  )
  await certificateNoticesApi.maintenanceRecord(
    'account-a',
    maintenance.id,
    new AbortController().signal,
  )
  await certificateNoticesApi.maintenanceRequests('account-a', 0, new AbortController().signal)
  await certificateNoticesApi.maintenanceRequest(
    'account-a',
    maintenance.id,
    new AbortController().signal,
  )
  const writes = calls.filter((call) => call.options?.method === 'POST')
  assert.equal(writes.length, 4)
  assert.equal(events.filter((event) => event === 'console-content-read').length, 4)
  assert(
    writes.every(
      (call) =>
        (call.options!.headers as Record<string, string>)['X-CSRF-Token'] === 'synthetic-csrf',
    ),
  )
  assert(
    calls.every((call) => call.path === '/api/auth/session' || call.path.startsWith(root + '/')),
  )
  assert.deepEqual(JSON.parse(writes[1].options!.body as string), {
    preview_id: original.id,
    confirm: true,
  })
  const before = calls.length
  await assert.rejects(certificateNoticesApi.requests('account-a', 1, new AbortController().signal))
  await assert.rejects(
    certificateNoticesApi.record('account-a', '../outside', new AbortController().signal),
  )
  assert.equal(calls.length, before)
  mode = 'changed'
  sessions = 0
  await assert.rejects(
    certificateNoticesApi.record('account-a', original.id, new AbortController().signal),
    /account changed/,
  )
  mode = 'gateway'
  await assert.rejects(
    certificateNoticesApi.record('account-a', original.id, new AbortController().signal),
    (error: Error) => {
      assert.doesNotMatch(error.message, /private-upstream-marker/)
      return (error as ConsoleReadError).status === 503
    },
  )
})
test('apply and receipt replies must match the selected reference at the API boundary', async (t) => {
  windowFor(t)
  t.mock.method(globalThis, 'fetch', async (input: string | URL | Request) => {
    if (String(input) === '/api/auth/session')
      return Response.json({
        state: 'authenticated',
        context_id: 'account-a',
        csrf_token: 'synthetic-csrf',
      })
    const path = String(input),
      wrong = 'f'.repeat(32)
    if (path.includes('/maintenance/'))
      return Response.json(
        path.includes('/previews/')
          ? { ...maintenance, id: wrong, window: { ...maintenance.window, id: wrong } }
          : { ...maintenanceResult, id: wrong, window: { ...maintenance.window, id: wrong } },
      )
    return Response.json(
      path.includes('/previews/') ? { ...original, id: wrong } : { ...result, id: wrong },
    )
  })
  await assert.rejects(
    certificateNoticesApi.apply('account-a', original.id, new AbortController().signal),
  )
  await assert.rejects(
    certificateNoticesApi.receipt('account-a', original.id, new AbortController().signal),
  )
  await assert.rejects(
    certificateNoticesApi.maintenanceApply(
      'account-a',
      maintenance.id,
      new AbortController().signal,
    ),
  )
  await assert.rejects(
    certificateNoticesApi.maintenanceReceipt(
      'account-a',
      maintenance.id,
      new AbortController().signal,
    ),
  )
})
test('untrusted account errors stay private and an aborted old401 cannot revoke a new account', async (t) => {
  const mocked = t.mock.method(authApi, 'session', async () => {
    throw Error('The signed-in account changed. private-marker')
  })
  await assert.rejects(
    certificateNoticesApi.apply('account-a', original.id, new AbortController().signal),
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
      return Response.json({
        state: 'authenticated',
        context_id: 'account-a',
        csrf_token: 'synthetic-csrf',
      })
    return await new Promise<Response>((resolve) => {
      release = resolve
    })
  })
  const abort = new AbortController(),
    pending = certificateNoticesApi.apply('account-a', original.id, abort.signal)
  await setImmediate()
  abort.abort()
  release(Response.json({ detail: 'old-private' }, { status: 401 }))
  await assert.rejects(pending, { name: 'AbortError' })
  assert.deepEqual(events, [])
  const fresh = certificateNoticesApi.apply('account-a', original.id, new AbortController().signal)
  await setImmediate()
  release(Response.json({ detail: 'current-private' }, { status: 401 }))
  await assert.rejects(fresh, (error: Error) => {
    assert.doesNotMatch(error.message, /current-private/)
    return (error as ConsoleReadError).status === 401
  })
  assert.deepEqual(events, ['console-session-expired'])
})
