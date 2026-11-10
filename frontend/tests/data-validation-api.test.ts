import assert from 'node:assert/strict'
import { test, type TestContext } from 'node:test'
import {
  dataValidationApi,
  parseOptions,
  type DataValidationPreview,
  type DataValidationStatus,
} from '../src/api/data-validation.ts'
import {
  describeOutcome,
  recordedTarget,
} from '../src/features/inventory/data-validation-labels.ts'

const id = 'a'.repeat(32)
const trace = 'b'.repeat(32)
const context = 'original-context'
const base = '/api/inventory/data-validation'
const at = '2026-10-21T12:00:00Z'
const session = { state: 'authenticated', context_id: context, csrf_token: 'fresh-csrf' }
const nativeDetail = 'NATIVE_PROXY_DETAIL_SENTINEL 10.20.30.40'

function browser(t: TestContext) {
  const events: string[] = []
  const prior = Object.getOwnPropertyDescriptor(globalThis, 'window')
  Object.defineProperty(globalThis, 'window', {
    configurable: true,
    value: { dispatchEvent: (event: Event) => events.push(event.type) },
  })
  t.after(() => {
    if (prior) Object.defineProperty(globalThis, 'window', prior)
    else Reflect.deleteProperty(globalThis, 'window')
  })
  return events
}

function preview(): DataValidationPreview {
  return {
    id,
    operation: 'machine',
    source: 'hosting',
    selector: 'relational',
    kind: 'relational',
    source_label: 'Hosting Server',
    selector_label: 'Relational store',
    native_request: 'One POST.',
    scope: 'Reported by this Server.',
    single_attempt: true,
    automatic_retry: false,
    request_timeout_seconds: 60,
    wait_limit_seconds: 150,
    captured_at: at,
    created_at: at,
    expires_at: '2026-10-21T12:02:00Z',
  }
}

function settled(changes: Partial<DataValidationStatus> = {}): DataValidationStatus {
  return {
    id,
    operation: 'machine',
    source: 'hosting',
    selector: 'relational',
    kind: 'relational',
    source_label: 'Hosting Server',
    selector_label: 'Relational store',
    state: 'settled',
    progress: 'settled',
    created_at: at,
    expires_at: '2026-10-21T12:02:00Z',
    claimed_at: '2026-10-21T12:00:10Z',
    intent_at: '2026-10-21T12:00:11.000001Z',
    settled_at: '2026-10-21T12:00:12Z',
    observed_at: '2026-10-21T12:00:11.000002Z',
    abandon_reason: null,
    send_fence: 'passed',
    outcome: 'response_admitted',
    unknown_reason: null,
    native_code: null,
    http_status: 200,
    duration_ms: 40,
    facts: {
      acknowledgement: 'acknowledged',
      association: 'machine_listed',
      role: 'PRIMARY',
      machine_status: 'Started',
      machine_health: 'Healthy',
      store_health: 'HealthyWithWarning',
      cluster_status: null,
    },
    preview_trace: trace,
    apply_trace: trace,
    ...changes,
  }
}

const unknown = settled({
  outcome: 'unknown',
  unknown_reason: 'response_withheld',
  observed_at: null,
  facts: null,
  http_status: null,
})

test('mutations take fresh CSRF and exact account context; reads have no activity or CSRF', async (t) => {
  const events = browser(t)
  const calls: { path: string; options: RequestInit }[] = []
  let csrf = 0
  t.mock.method(globalThis, 'fetch', async (path: string, options: RequestInit) => {
    calls.push({ path, options })
    if (path === '/api/auth/session')
      return Response.json({ ...session, csrf_token: `fresh-${++csrf}` })
    const body = path.endsWith('/previews') ? preview() : settled()
    return Response.json(body, {
      headers: options.method === 'POST' ? { 'X-Console-Trace-Id': trace } : {},
    })
  })
  const signal = new AbortController().signal
  const request = { operation: 'machine' as const, source: 'hosting', selector: 'relational' }
  assert.deepEqual(await dataValidationApi.preview(context, request, signal), {
    data: preview(),
    traceId: trace,
  })
  assert.deepEqual(await dataValidationApi.apply(context, preview(), signal), {
    data: settled(),
    traceId: trace,
  })
  assert.deepEqual(await dataValidationApi.status(id, signal), { data: settled(), traceId: null })
  const writes = calls.filter((call) => call.options.method === 'POST')
  assert.deepEqual(
    writes.map((call) => call.path),
    [`${base}/previews`, `${base}/${id}/apply`],
  )
  assert.deepEqual(
    writes.map((call) => JSON.parse(call.options.body as string)),
    [request, {}],
  )
  assert.deepEqual(
    writes.map((call) => new Headers(call.options.headers).get('X-CSRF-Token')),
    ['fresh-1', 'fresh-2'],
  )
  const read = calls[calls.length - 1]
  assert.equal(read.path, `${base}/${id}`)
  assert.equal(read.options.cache, 'no-store')
  assert.equal(new Headers(read.options.headers).get('X-CSRF-Token'), null)
  assert.deepEqual(events, ['console-content-read', 'console-content-read'])

  calls.length = 0
  await assert.rejects(
    dataValidationApi.apply('replaced-context', preview(), signal),
    /account changed/,
  )
  assert.deepEqual(
    calls.map((call) => call.path),
    ['/api/auth/session'],
  )
})

test('malformed aliases, IDs and coerced values are refused before any session or action fetch', async (t) => {
  browser(t)
  const calls: string[] = []
  t.mock.method(globalThis, 'fetch', async (path: string) => {
    calls.push(path)
    return Response.json(session)
  })
  const signal = new AbortController().signal
  const requests: unknown[] = [
    { operation: 'machine', source: 'hosting\n', selector: 'relational' },
    { operation: 'machine', source: ['hosting'], selector: 'relational' },
    { operation: 'machine', source: 'hosting', selector: ['relational'] },
    { operation: 'validate_all', source: 'hosting', selector: 'relational' },
    { operation: 'validate_all', source: { toString: () => 'hosting' }, selector: null },
  ]
  for (const request of requests)
    await assert.rejects(
      dataValidationApi.preview(context, request as never, signal),
      /granted configured/,
    )
  for (const bad of [`${id}\n`, id.toUpperCase(), ['a'.repeat(32)]])
    await assert.rejects(dataValidationApi.status(bad as never, signal), /valid saved/)
  await assert.rejects(
    dataValidationApi.apply(context, { ...preview(), id: `${id}\n` }, signal),
    /valid Data Store/,
  )
  assert.deepEqual(calls, [])
})

test('strict parsing rejects extra, missing, mismatched, normalized or inconsistent evidence', async (t) => {
  browser(t)
  const bodies: unknown[] = [
    { ...settled(), secret: 'x' },
    Object.fromEntries(Object.entries(settled()).filter(([key]) => key !== 'facts')),
    settled({ id: 'c'.repeat(32) }),
    settled({ outcome: 'unknown', unknown_reason: null }),
    settled({ facts: { ...settled().facts!, role: 'Primary' } }),
    settled({ facts: { ...settled().facts!, association: 'not_listed' } }),
    settled({ state: 'intent_recorded', progress: 'settled' }),
    settled({ operation: 'validate_all', selector: null, kind: null, selector_label: null }),
    // A relational action cannot carry spatiotemporal node or cluster facts.
    settled({
      facts: {
        ...settled().facts!,
        association: 'node_listed',
        role: null,
        machine_status: null,
        machine_health: null,
        cluster_status: 'GREEN',
      },
    }),
    // Admitted responses need HTTP 200 and an observation inside intent and settlement.
    settled({ http_status: 201 }),
    settled({ observed_at: '2026-10-21T12:00:11.000000Z' }),
    settled({ observed_at: '2026-10-21T12:00:13Z' }),
    // Calendar normalization and non-UTC offsets are not exact instants.
    settled({ created_at: '2026-02-30T12:00:00Z', expires_at: '2026-03-02T12:02:00Z' }),
    settled({ settled_at: '2026-10-21T15:00:12+03:00' }),
    // Absent stages must agree with the state.
    settled({ state: 'claimed', progress: 'claim_pending' }),
    settled({ claimed_at: '2026-10-21T12:02:00Z' }),
    settled({ selector_label: 'x'.repeat(81) }),
  ]
  let index = 0
  t.mock.method(globalThis, 'fetch', async () => Response.json(bodies[index++]))
  for (let count = 0; count < bodies.length; count++)
    await assert.rejects(
      dataValidationApi.status(id, new AbortController().signal),
      /valid Data Store/,
      `body ${count}`,
    )
  assert.equal(index, bodies.length)
})

test('options are bounded, unique and machine selectors need a machine-granted Server', () => {
  const server = { key: 'hosting', label: 'Hosting Server', operations: ['machine'] }
  const machine = {
    key: 'store',
    label: 'Store',
    source: 'hosting',
    source_label: 'Hosting Server',
    kind: 'graph',
    kind_label: 'Graph (declared)',
  }
  assert.equal(
    parseOptions({ enabled: true, servers: [server], machines: [machine] }).enabled,
    true,
  )
  for (const body of [
    { enabled: true, servers: [server, server], machines: [] },
    { enabled: true, servers: [{ ...server, operations: ['machine', 'machine'] }], machines: [] },
    { enabled: true, servers: [server], machines: [machine, machine] },
    { enabled: true, servers: [{ ...server, operations: ['validate_all'] }], machines: [machine] },
    { enabled: true, servers: [server], machines: [{ ...machine, source: 'other' }] },
    { enabled: true, servers: [server], machines: [{ ...machine, source_label: 'Renamed' }] },
    { enabled: false, servers: [server], machines: [] },
  ])
    assert.throws(() => parseOptions(body), /valid Data Store/)
})

test('refusals render fixed text only; late or aborted 401s never expire the replacement session', async (t) => {
  const events = browser(t)
  let respond = () =>
    Response.json({ detail: nativeDetail, code: 'DATA_VALIDATION_TARGET_BUSY' }, { status: 409 })
  t.mock.method(globalThis, 'fetch', async () => respond())
  const signal = new AbortController().signal
  await assert.rejects(dataValidationApi.history(signal), (error: Error) => {
    assert.doesNotMatch(error.message, /SENTINEL|10\.20/)
    return /in progress/.test(error.message)
  })
  respond = () => new Response(`<html>${nativeDetail}</html>`, { status: 502 })
  await assert.rejects(dataValidationApi.history(signal), (error: Error) => {
    assert.doesNotMatch(error.message, /SENTINEL/)
    return /could not confirm/.test(error.message)
  })
  respond = () => Response.json({ detail: nativeDetail, code: 'SESSION_EXPIRED' }, { status: 401 })
  await assert.rejects(dataValidationApi.history(signal), /session ended/)
  assert.deepEqual(events, ['console-session-expired'])

  const abort = new AbortController()
  respond = () => {
    abort.abort()
    return Response.json({ detail: 'Sign in.' }, { status: 401 })
  }
  await assert.rejects(dataValidationApi.history(abort.signal))
  assert.deepEqual(events, ['console-session-expired'])
})

test('saved outcomes use recorded labels and no success or health verdict', () => {
  assert.match(describeOutcome(unknown), /Outcome unknown.*withheld/)
  assert.match(
    describeOutcome(
      settled({ outcome: 'refused', facts: null, observed_at: null, http_status: 403 }),
    ),
    /does not prove no work ran/,
  )
  // An in-body refusal keeps its ArcGIS code distinct from the HTTP 200 that carried it.
  const inBody = describeOutcome(
    settled({
      outcome: 'refused',
      facts: null,
      observed_at: null,
      http_status: 200,
      native_code: 498,
    }),
  )
  assert.match(inBody, /ArcGIS 498/)
  assert.match(inBody, /HTTP 200/)
  assert.match(describeOutcome(settled()), /do not prove every check ran/)
  for (const status of [unknown, settled()])
    assert.doesNotMatch(describeOutcome(status), /healthy|succeeded/i)
  assert.equal(recordedTarget(settled()), 'Relational store · Hosting Server')
  assert.equal(
    recordedTarget(settled({ source_label: null, selector_label: null })),
    'Label not recorded (selector alias relational) · Label not recorded (Server alias hosting)',
  )
})
