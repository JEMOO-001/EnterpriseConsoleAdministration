import assert from 'node:assert/strict'
import { test, type TestContext } from 'node:test'
import { QueryClient } from '@tanstack/react-query'
import {
  usageAssociationsApi,
  validUsageAssociationSelection,
  type UsageAssociations,
} from '../src/api/usage-associations.ts'
import { purgeSessionQueries } from '../src/features/auth/session-cache.ts'

const SOURCE = 'hosting'
const REPORT = `report-${'a'.repeat(16)}`
const RESOURCE = `resource-${'b'.repeat(16)}`
const INVALID = /configured source associations could not be verified/i

function associations(): UsageAssociations {
  return {
    source: SOURCE,
    report_ref: REPORT,
    resource_ref: RESOURCE,
    source_checked_at: '2026-10-16T09:00:00.000001Z',
    checked_at: '2026-10-16T09:00:00.000002Z',
    destinations: [
      { kind: 'host', source: 'windows_one' },
      { kind: 'database', source: 'database_one' },
    ],
    basis: 'current_backend_configuration',
    dependency_status: 'not_established',
    historical_association: 'not_established',
    interpretation: [
      'These operator-configured associations do not establish a dependency or historical relation.',
    ],
  }
}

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

const read = (signal = new AbortController().signal) =>
  usageAssociationsApi.read(SOURCE, REPORT, RESOURCE, signal)

test('association reads use only a fixed GET selection with cancellation and no activity event or native metric read', async (t) => {
  const activity = browser(t)
  const calls: { path: string; options: RequestInit }[] = []
  t.mock.method(globalThis, 'fetch', async (path: string, options: RequestInit) => {
    calls.push({ path, options })
    return Response.json(associations())
  })
  const controller = new AbortController()
  const signal = controller.signal
  const result = await read(signal)
  assert.equal(calls.length, 1)
  const url = new URL(calls[0].path, 'http://console.invalid')
  assert.equal(url.pathname, '/api/monitoring/history/associations')
  assert.deepEqual(
    [...url.searchParams],
    [
      ['source', SOURCE],
      ['report_ref', REPORT],
      ['resource_ref', RESOURCE],
    ],
  )
  assert.equal(calls[0].options.method, 'GET')
  controller.abort()
  assert.equal(calls[0].options.signal?.aborted, true)
  assert.equal(calls[0].options.body, undefined)
  assert.equal(calls[0].options.cache, 'no-store')
  assert.equal(calls[0].options.credentials, 'same-origin')
  assert.equal(new Headers(calls[0].options.headers).get('Accept'), 'application/json')
  assert.equal(new Headers(calls[0].options.headers).get('X-Console-Request'), '1')
  assert.equal(new Headers(calls[0].options.headers).get('X-CSRF-Token'), null)
  assert.deepEqual(result, associations())
  assert.deepEqual(activity, [])
})

test('current configured relation preserves unknown dependency and history and projects no private fields', async (t) => {
  browser(t)
  const body = associations()
  Object.assign(body, {
    uri: 'https://synthetic-private.invalid/resource',
    address: 'synthetic-private-address',
    source_fingerprint: 'synthetic-private-fingerprint',
  })
  Object.assign(body.destinations[0], {
    host: 'synthetic-private-host',
    executor: 'synthetic-private-executor',
  })
  t.mock.method(globalThis, 'fetch', async () => Response.json(body))
  const result = await read()
  assert.equal(result.basis, 'current_backend_configuration')
  assert.equal(result.dependency_status, 'not_established')
  assert.equal(result.historical_association, 'not_established')
  assert.equal(result.source_checked_at, '2026-10-16T09:00:00.000001Z')
  assert.deepEqual(Object.keys(result.destinations[0]), ['kind', 'source'])
  assert.doesNotMatch(JSON.stringify(result), /synthetic-private/)
})

test('destinations are bounded unique kind-alias pairs while an empty result reveals no hidden counts', async (t) => {
  browser(t)
  let body: unknown = associations()
  t.mock.method(globalThis, 'fetch', async () => Response.json(body))
  body = {
    ...associations(),
    destinations: [
      { kind: 'host', source: 'shared' },
      { kind: 'database', source: 'shared' },
    ],
  }
  assert.equal((await read()).destinations.length, 2)
  body = {
    ...associations(),
    destinations: Array.from({ length: 16 }, (_, index) => ({
      kind: 'host',
      source: `host_${index}`,
    })),
  }
  assert.equal((await read()).destinations.length, 16)
  for (const destinations of [
    [
      { kind: 'host', source: 'duplicate' },
      { kind: 'host', source: 'duplicate' },
    ],
    Array.from({ length: 17 }, (_, index) => ({ kind: 'host', source: `host_${index}` })),
  ]) {
    body = { ...associations(), destinations }
    await assert.rejects(read(), INVALID)
  }
  body = { ...associations(), destinations: [], hidden_count: 10 }
  const result = await read()
  assert.deepEqual(result.destinations, [])
  assert.equal(Object.hasOwn(result, 'hidden_count'), false)
})

test('responses must match the exact current selection and cannot claim verified dependency or historical relation', async (t) => {
  browser(t)
  let body: unknown
  t.mock.method(globalThis, 'fetch', async () => Response.json(body))
  for (const patch of [
    { source: 'another-server' },
    { report_ref: `report-${'c'.repeat(16)}` },
    { resource_ref: `resource-${'d'.repeat(16)}` },
    { basis: 'native_verified_dependency' },
    { dependency_status: 'established' },
    { historical_association: 'established' },
  ]) {
    body = { ...associations(), ...patch }
    await assert.rejects(read(), INVALID)
  }
})

test('malformed rendered destinations, UTC calendar times and interpretation fields are withheld', async (t) => {
  browser(t)
  let body: unknown
  t.mock.method(globalThis, 'fetch', async () => Response.json(body))
  const destinations: unknown[] = [
    null,
    [],
    {},
    { kind: 'service', source: 'host_one' },
    { kind: 'host', source: 'https://outside.invalid' },
    { kind: 'host', source: 'host & other' },
    { kind: 'host', source: 'x'.repeat(49) },
    { kind: 'host', source: null },
  ]
  for (const candidate of [
    null,
    [],
    { ...associations(), destinations: null },
    { ...associations(), checked_at: 'invalid' },
    { ...associations(), source_checked_at: '2026-10-16T09:00:00' },
    { ...associations(), source_checked_at: '2026-10-16T09:00:00+03:00' },
    { ...associations(), source_checked_at: '2026-02-30T09:00:00Z' },
    { ...associations(), source_checked_at: '2026-10-16T09:00:00.000003Z' },
    { ...associations(), interpretation: null },
    { ...associations(), interpretation: [null] },
    { ...associations(), interpretation: [''] },
    { ...associations(), interpretation: ['x'.repeat(2049)] },
    { ...associations(), interpretation: Array(9).fill('note') },
    ...destinations.map((destination) => ({ ...associations(), destinations: [destination] })),
  ]) {
    body = candidate
    await assert.rejects(read(), INVALID)
  }
  body = { ...associations(), source_checked_at: '2026-10-16T09:00:00.000001+00:00' }
  assert.equal((await read()).destinations.length, 2)
})

test('invalid source and opaque references cannot create any request', async (t) => {
  browser(t)
  const request = t.mock.method(globalThis, 'fetch', async () => Response.json(associations()))
  for (const [source, report, resource] of [
    ['https://outside.invalid', REPORT, RESOURCE],
    [SOURCE, '../report', RESOURCE],
    [SOURCE, REPORT, 'raw-service-name'],
    [SOURCE, REPORT, `resource-${'A'.repeat(16)}`],
  ]) {
    assert.equal(validUsageAssociationSelection(source, report, resource), false)
    await assert.rejects(
      usageAssociationsApi.read(source, report, resource, new AbortController().signal),
      /Choose a configured Server/,
    )
  }
  assert.equal(request.mock.callCount(), 0)
})

test('session expiry uses shared recovery while malformed successful JSON and gateway failures stay safe', async (t) => {
  const activity = browser(t)
  let response = Response.json({ detail: 'Session ended' }, { status: 401 })
  t.mock.method(globalThis, 'fetch', async () => response)
  await assert.rejects(read(), /Session ended/)
  assert.deepEqual(activity, ['console-session-expired'])
  response = new Response('{"uri":"synthetic-private-uri"', { status: 200 })
  await assert.rejects(read(), (error: unknown) => {
    assert.ok(error instanceof Error)
    assert.match(error.message, INVALID)
    assert.doesNotMatch(error.message, /synthetic-private/)
    return true
  })
  response = new Response('synthetic-private-gateway', { status: 502 })
  await assert.rejects(read(), /could not be read\. Try again explicitly/)
  assert.deepEqual(activity, ['console-session-expired'])
})

test('cancelled association requests never return evidence even when fetch ignores its signal', async (t) => {
  const activity = browser(t)
  const controller = new AbortController()
  t.mock.method(globalThis, 'fetch', async () => {
    controller.abort()
    return Response.json(associations())
  })
  await assert.rejects(read(controller.signal), { name: 'AbortError' })
  assert.deepEqual(activity, [])
})

test('account changes cancel private association evidence and late completions cannot restore purged data', async () => {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  const previous = ['usage-associations', 'previous-context', SOURCE, REPORT, RESOURCE]
  const current = ['usage-associations', 'current-context', SOURCE, REPORT, RESOURCE]
  let finish: (value: UsageAssociations) => void = () => {}
  let began: () => void = () => {}
  const started = new Promise<void>((resolve) => {
    began = resolve
  })
  let signal: AbortSignal | undefined
  const pending = client.fetchQuery({
    queryKey: previous,
    queryFn: (context) => {
      signal = context.signal
      began()
      return new Promise<UsageAssociations>((resolve) => {
        finish = resolve
      })
    },
  })
  const cancelled = assert.rejects(pending)
  await started
  client.setQueryData(current, associations())
  await purgeSessionQueries(client, {
    state: 'authenticated',
    context_id: 'current-context',
  } as Parameters<typeof purgeSessionQueries>[1])
  await cancelled
  assert.equal(signal?.aborted, true)
  finish(associations())
  await Promise.resolve()
  assert.equal(client.getQueryCache().find({ queryKey: previous, exact: true }), undefined)
  assert.deepEqual(client.getQueryData(current), associations())
  await purgeSessionQueries(client, {
    state: 'expired',
    context_id: 'current-context',
  } as Parameters<typeof purgeSessionQueries>[1])
  assert.equal(client.getQueryCache().find({ queryKey: current, exact: true }), undefined)
  client.clear()
})
