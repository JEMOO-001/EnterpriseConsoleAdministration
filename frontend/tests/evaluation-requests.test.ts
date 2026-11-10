import assert from 'node:assert/strict'
import { test } from 'node:test'
import { setImmediate } from 'node:timers/promises'
import { alertPreview } from '../src/api/alert-evaluation-contract.ts'
import { evaluationRequest, evaluationRequestPage } from '../src/api/evaluation-requests.ts'
import { alertRecordsApi } from '../src/api/alert-records.ts'
import { AlertsController } from '../src/features/alerts/alerts-controller.ts'
import { EvaluationRequestsController } from '../src/features/alerts/evaluation-requests-controller.ts'
import { ConsoleReadError } from '../src/api/session-read.ts'
import { alertsApi } from '../src/api/alerts.ts'
import { authApi } from '../src/api/auth.ts'

const stamp = '2026-10-25T00:00:00Z'
const proposal = alertPreview({
  id: 'a'.repeat(32),
  probe: 'portal',
  revision: 0,
  created_at: stamp,
  expires_at: '2026-10-25T00:02:00Z',
  evidence: { anchor_id: 'b'.repeat(32), decision: 'unknown', observations: [] },
  proposed: 'unknown',
  maintenance_revision: 0,
  maintenance_window_id: null,
  suppressed: false,
  state: 'preview',
  result: null,
})
const outcome = alertPreview({
  ...proposal,
  state: 'applied',
  result: {
    id: 'c'.repeat(32),
    probe: 'portal',
    revision: 1,
    evaluated_at: '2026-10-25T00:00:01Z',
    evidence: proposal.evidence,
    outcome: 'unknown',
    inbox: false,
    suppressed: false,
    maintenance_window_id: null,
    alert_id: null,
    active_alert: null,
    active_since: null,
  },
})
const unknown = evaluationRequest({
  id: proposal.id,
  requested_at: stamp,
  proposal,
  outcome: null,
  limited: false,
})
const known = evaluationRequest({ ...unknown, outcome })
const page = { records: [unknown], start: 0, next_start: -1, limited: false, checked_at: stamp }

test('evaluation requests project only exact original and committed evidence with microsecond chronology', () => {
  const safe = evaluationRequest({
    ...unknown,
    raw: 'private-marker',
    proposal: {
      ...proposal,
      raw: 'private-marker',
      evidence: { ...proposal.evidence, raw: 'private-marker' },
    },
  })
  assert.doesNotMatch(JSON.stringify(safe), /private-marker|raw/)
  assert.equal(safe.outcome, null)
  for (const patch of [
    { id: 'd'.repeat(32) },
    { requested_at: proposal.expires_at },
    { requested_at: '2026-10-24T23:59:59.999999Z' },
    { limited: 'false' },
    { proposal: outcome },
    { outcome, limited: true },
    {
      outcome: {
        ...outcome,
        result: { ...outcome.result, evidence: { ...proposal.evidence, decision: 'down' } },
      },
    },
    {
      outcome: {
        ...outcome,
        created_at: '2026-10-25T00:00:01Z',
        expires_at: '2026-10-25T00:02:01Z',
      },
    },
    {
      requested_at: '2026-10-25T00:00:01Z',
      outcome: { ...outcome, result: { ...outcome.result, evaluated_at: stamp } },
    },
  ])
    assert.throws(() => evaluationRequest({ ...unknown, ...patch }), /bounded private record/)
  assert.equal(evaluationRequest(known).outcome?.result?.outcome, 'unknown')
})

test('evaluation request pages allow honest empty continuation and reject position duplicate and future mismatches', () => {
  assert.equal(
    evaluationRequestPage({ ...page, records: [], limited: true, next_start: 20 }, 0).next_start,
    20,
  )
  for (const patch of [
    { start: 20 },
    { records: [unknown, unknown] },
    { next_start: 40 },
    { records: [], limited: false, next_start: 20 },
    { records: [known] },
    { records: [{ ...unknown, limited: true }], limited: false },
  ])
    assert.throws(() => evaluationRequestPage({ ...page, ...patch }, 0), /bounded private record/)
})

test('restoration never sends evaluation or revives consent and known state cannot regress', async () => {
  let writes = 0,
    reads = 0
  const api = {
    ...alertsApi,
    apply: async () => {
      writes++
      return outcome.result!
    },
    receipt: async () => {
      reads++
      throw new ConsoleReadError(404, 'Receipt unavailable')
    },
  }
  const records = {
    ...alertRecordsApi,
    record: async () => ({ preview: outcome, checked_at: '2026-10-25T00:00:01Z' }),
  }
  const controller = new AlertsController('account-a', api, undefined, undefined, records)
  assert.equal(controller.restoreRequest(unknown), true)
  assert.equal(writes, 0)
  assert.equal(reads, 0)
  assert.equal(controller.snapshot().uncertain, true)
  await controller.apply()
  await controller.receipt()
  assert.equal(controller.snapshot().uncertain, true)
  assert.equal(writes, 0)
  await controller.record()
  assert.equal(controller.snapshot().preview?.state, 'applied')
  assert.equal(controller.snapshot().uncertain, false)
  assert.equal(controller.restoreRequest(unknown), false)
  assert.equal(controller.snapshot().preview?.state, 'applied')
  assert.equal(writes, 0)
})

test('restoration moves its locally dismissed duty back to current action without losing another unresolved reference', async () => {
  let chosen = proposal,
    writes = 0
  const rules = (['portal', 'sharing'] as const).map((probe) => ({
    probe,
    revision: 0,
    retained_evaluations: 0,
    archived_evaluations: 0,
    active_alert: null,
    active_since: null,
    active_evidence: null,
    last_evaluation: null,
    maintenance: { revision: 0, scheduled_windows: 0, changed_at: null, window: null },
  }))
  const status = { rules, checked_at: stamp, latest_job_id: proposal.evidence.anchor_id }
  const history = { view: 'recent' as const, events: [], next_start: -1, checked_at: stamp }
  const api = {
    ...alertsApi,
    status: async () => status,
    history: async () => history,
    preview: async () => chosen,
    apply: async () => {
      writes++
      throw new Error('Synthetic lost reply')
    },
    receipt: async () => {
      throw new ConsoleReadError(404, 'Missing')
    },
    inspection: async () => ({ status, history }),
  }
  const controller = new AlertsController('account-a', api)
  for (const identifier of [proposal.id, 'd'.repeat(32)]) {
    chosen = alertPreview({ ...proposal, id: identifier })
    await controller.load()
    await controller.preview('portal')
    await controller.apply()
    await controller.inspectForDismissal()
    const review = controller.snapshot().recovery
    assert(review)
    controller.dismissUnknown(review, true)
  }
  assert.equal(controller.snapshot().unresolved.length, 2)
  assert.equal(controller.restoreRequest(unknown), true)
  assert.equal(controller.snapshot().uncertain, true)
  assert.deepEqual(
    controller.snapshot().unresolved.map((item) => item.previewId),
    ['d'.repeat(32)],
  )
  await controller.apply()
  assert.equal(writes, 2)
  const other = evaluationRequest({
    ...unknown,
    id: 'd'.repeat(32),
    proposal: { ...proposal, id: 'd'.repeat(32) },
  })
  assert.equal(controller.restoreRequest(other), false)
  assert.equal(controller.snapshot().preview?.id, proposal.id)
})

test('request picker has no activation fetch and withholds a disposed account late result', async () => {
  let reads = 0,
    release!: (value: typeof unknown) => void,
    signal!: AbortSignal
  const api = {
    requests: async () => {
      reads++
      return page
    },
    request: async (_context: string, _id: string, current: AbortSignal) => {
      signal = current
      return await new Promise<typeof unknown>((resolve) => {
        release = resolve
      })
    },
  }
  const controller = new EvaluationRequestsController('account-a', api)
  controller.activate()
  assert.equal(reads, 0)
  await controller.page()
  const pending = controller.inspect(proposal.id)
  await setImmediate()
  controller.dispose()
  controller.activate()
  release(unknown)
  await pending
  assert.equal(signal.aborted, true)
  assert.equal(controller.snapshot().record, null)
  assert.equal(controller.snapshot().page, null)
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

test('actual evaluation request GETs keep fixed scope final account checks and safe gateway errors', async (t) => {
  const events: string[] = [],
    calls: { path: string; options?: RequestInit }[] = []
  windowFor(t, events)
  const account = { state: 'authenticated', context_id: 'account-a' }
  let mode: 'read' | 'changed' | 'gateway' | 'expired' = 'read',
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
      if (mode === 'gateway' || mode === 'expired')
        return Response.json(
          { detail: 'private-gateway-marker' },
          { status: mode === 'gateway' ? 503 : 401 },
        )
      return Response.json(path.includes('?') ? page : unknown)
    },
  )
  await alertRecordsApi.requests('account-a', 0, new AbortController().signal)
  await alertRecordsApi.request('account-a', proposal.id, new AbortController().signal)
  assert.deepEqual(
    calls.filter((call) => call.path.includes('/requests')).map((call) => call.path),
    ['/api/alerts/requests?start=0', '/api/alerts/requests/' + proposal.id],
  )
  assert(calls.every((call) => !call.options?.method || call.options.method === 'GET'))
  const before = calls.length
  await assert.rejects(
    alertRecordsApi.requests('account-a', 2501, new AbortController().signal),
    /bounded private record/,
  )
  assert.equal(calls.length, before)
  mode = 'changed'
  sessions = 0
  await assert.rejects(
    alertRecordsApi.request('account-a', proposal.id, new AbortController().signal),
    /account changed/,
  )
  for (const failure of ['gateway', 'expired'] as const) {
    mode = failure
    sessions = 0
    await assert.rejects(
      alertRecordsApi.request('account-a', proposal.id, new AbortController().signal),
      (error: Error) => {
        assert.doesNotMatch(error.message, /private-gateway-marker/)
        return (error as ConsoleReadError).status === (failure === 'gateway' ? 503 : 401)
      },
    )
  }
  assert.deepEqual(events, ['console-session-expired'])
})

test('request failures never retain an untrusted account-change error suffix', async (t) => {
  t.mock.method(authApi, 'session', async () => {
    throw new Error('The signed-in account changed. private-session-marker')
  })
  await assert.rejects(
    alertRecordsApi.request('account-a', proposal.id, new AbortController().signal),
    (error: Error) => {
      assert.match(error.message, /recorded evaluation request is unavailable/)
      assert.doesNotMatch(error.message, /private-session-marker|account changed/)
      return true
    },
  )
})

test('aborted late request401 cannot revoke a replacement account', async (t) => {
  const events: string[] = []
  windowFor(t, events)
  let release!: (value: Response) => void
  t.mock.method(globalThis, 'fetch', async (input: string | URL | Request) => {
    if (String(input) === '/api/auth/session')
      return Response.json({ state: 'authenticated', context_id: 'account-a' })
    return await new Promise<Response>((resolve) => {
      release = resolve
    })
  })
  const abort = new AbortController(),
    pending = alertRecordsApi.request('account-a', proposal.id, abort.signal)
  await setImmediate()
  abort.abort()
  release(Response.json({ detail: 'old-session' }, { status: 401 }))
  await assert.rejects(pending, { name: 'AbortError' })
  assert.deepEqual(events, [])
})
