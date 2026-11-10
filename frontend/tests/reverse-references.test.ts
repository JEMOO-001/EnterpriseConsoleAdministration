import assert from 'node:assert/strict'
import { afterEach, test } from 'node:test'
import {
  parseBatch,
  parseIndexStatus,
  parseReport,
  parseRefresh,
  parseUrlReport,
  reverseReferencesApi,
  UrlInputRefused,
  validReferenceUrl,
} from '../src/api/reverse-references.ts'

const TARGET = 'f'.repeat(32)
const SOURCE = 'a'.repeat(32)
const RUN = '1'.repeat(32)
const realFetch = globalThis.fetch
const realWindow = globalThis.window

afterEach(() => {
  globalThis.fetch = realFetch
  globalThis.window = realWindow
})

function listen() {
  const events: string[] = []
  globalThis.window = {
    dispatchEvent: (event: Event) => events.push(event.type),
  } as unknown as Window & typeof globalThis
  return events
}

function run(overrides: Record<string, unknown> = {}) {
  return {
    run_id: RUN,
    revision: 1,
    status: 'walking',
    blocked_reason: null,
    tie_uncertain: false,
    pages_completed: 1,
    sources: { parsed: 3, limited: 0, unsupported: 1, unreadable: 0 },
    edges: 4,
    started_at: '2026-10-22T10:00:00Z',
    updated_at: '2026-10-22T10:01:00.123456Z',
    finished_at: null,
    ...overrides,
  }
}

function status(overrides: Record<string, unknown> = {}) {
  return {
    run: run(),
    page_size: 50,
    max_sources: 20000,
    max_edges: 100000,
    limitations: ['Item-ID references only.'],
    checked_at: '2026-10-22T10:02:00Z',
    ...overrides,
  }
}

function item(id: string) {
  return {
    id,
    title: 'Synthetic map',
    item_type: 'Web Map',
    owner: 'owner',
    sharing: 'org',
    modified_ms: 5,
    tags: [],
    url: null,
    portal_item_url: `https://portal.test/home/item.html?id=${id}`,
  }
}

function report(overrides: Record<string, unknown> = {}) {
  return {
    target: item(TARGET),
    run_id: RUN,
    index: run(),
    matches: [
      {
        source: item(SOURCE),
        state: 'confirmed_now',
        paths: ['$.layers[0].itemId'],
        observed_at: '2026-10-22T10:01:00Z',
      },
    ],
    start: 0,
    next_start: null,
    withheld: false,
    partial: false,
    limitations: ['Item-ID references only.'],
    scope: 'Signed-in Portal user synthetic',
    checked_at: '2026-10-22T10:02:00Z',
    ...overrides,
  }
}

test('index status and runs are accepted only when internally coherent', () => {
  assert.equal(parseIndexStatus(status()).run?.run_id, RUN)
  assert.equal(parseIndexStatus(status({ run: null })).run, null)
  assert.equal(
    parseIndexStatus(
      status({
        run: run({
          status: 'walk_finished',
          finished_at: '2026-10-22T10:01:00.123456+00:00',
        }),
      }),
    ).run?.status,
    'walk_finished',
  )
  for (const bad of [
    run({ status: 'complete' }),
    run({ status: 'blocked' }),
    run({ blocked_reason: 'tie_limit' }),
    run({ status: 'walk_finished' }),
    run({ finished_at: '2026-10-22T10:01:00Z' }),
    run({ status: 'walk_finished', finished_at: '2026-10-22T10:01:00.123457Z' }),
    run({ status: 'walk_finished', finished_at: '2026-10-22T09:59:59.999999Z' }),
    run({ run_id: [RUN] }),
    run({ revision: -1 }),
    run({ edges: 100001 }),
    run({ sources: { parsed: 20001, limited: 0, unsupported: 0, unreadable: 0 } }),
    run({ updated_at: '2026-10-22T09:00:00Z' }),
  ])
    assert.throws(() => parseIndexStatus(status({ run: bad })), /could not be verified/)
})

test('times must be exact aware UTC calendar instants', () => {
  for (const value of [
    '2026-02-30T10:00:00Z',
    '2026-10-22T24:00:00Z',
    '2026-10-22T10:00:00',
    '2026-10-22T10:00:00+02:00',
    '2026-10-22 10:00:00Z',
    '2026-10-22T10:00:00.1234567Z',
    'Thu, 22 Oct 2026 10:00:00 GMT',
    1792663200000,
  ])
    assert.throws(
      () => parseIndexStatus(status({ checked_at: value })),
      /could not be verified/,
      String(value),
    )
})

test('fixed status limits must match the server contract', () => {
  for (const overrides of [
    { page_size: 0 },
    { page_size: 100 },
    { max_sources: 0 },
    { max_sources: 30000 },
    { max_edges: 0 },
    { max_edges: 200000 },
    { limitations: [] },
  ])
    assert.throws(() => parseIndexStatus(status(overrides)), /could not be verified/)
})

test('a batch answer must advance exactly the run that was sent', () => {
  const sent = parseIndexStatus(status({ run: run({ revision: 0 }) })).run!
  assert.equal(
    parseBatch({ outcome: 'advanced', run: run(), checked_at: '2026-10-22T10:02:00Z' }, sent).run
      .revision,
    1,
  )
  for (const body of [
    { outcome: 'advanced', run: run({ revision: 2 }), checked_at: '2026-10-22T10:02:00Z' },
    {
      outcome: 'advanced',
      run: run({ run_id: '2'.repeat(32) }),
      checked_at: '2026-10-22T10:02:00Z',
    },
    {
      outcome: 'advanced',
      run: run({ started_at: '2026-10-22T09:00:00Z' }),
      checked_at: '2026-10-22T10:02:00Z',
    },
    { outcome: 'blocked', run: run(), checked_at: '2026-10-22T10:02:00Z' },
    { outcome: 'finished', run: run(), checked_at: '2026-10-22T10:02:00Z' },
    { outcome: 'advanced', run: run(), checked_at: '2026-10-22T10:02:00' },
  ])
    assert.throws(() => parseBatch(body, sent), /could not be verified/)
})

test('lookup reports must match the selected item, page and run with no impossible evidence', () => {
  assert.equal(parseReport(report(), TARGET, 0).matches[0].state, 'confirmed_now')
  const match = (
    state: string,
    paths: string[],
    id = SOURCE,
    observed = '2026-10-22T10:01:00Z',
  ) => ({
    source: item(id),
    state,
    paths,
    observed_at: observed,
  })
  for (const [body, target, start] of [
    [report(), SOURCE, 0],
    [report(), TARGET, 10],
    [report({ run_id: '2'.repeat(32) }), TARGET, 0],
    [report({ run_id: null }), TARGET, 0],
    [report({ next_start: 20 }), TARGET, 0],
    [report({ index: null, run_id: null }), TARGET, 0],
    [report({ index: null, run_id: null, matches: [], withheld: true }), TARGET, 0],
    [report({ matches: [match('not_observed_now', ['$.x'])] }), TARGET, 0],
    [report({ matches: [match('confirmed_now', [])] }), TARGET, 0],
    [report({ matches: [match('unknown_now', [], TARGET)] }), TARGET, 0],
    [report({ matches: [match('unknown_now', [], SOURCE, '2026-13-01T00:00:00Z')] }), TARGET, 0],
    [report({ matches: Array.from({ length: 11 }, () => report().matches[0]) }), TARGET, 0],
    [report({ withheld: 'no' }), TARGET, 0],
  ] as const)
    assert.throws(() => parseReport(body, target, start), /could not be verified/)
})

test('status reads are not session activity and lookups refuse invalid pages before any request', async () => {
  const events = listen()
  let requests = 0
  globalThis.fetch = (async () => {
    requests += 1
    return new Response(JSON.stringify(status({ run: null })), { status: 200 })
  }) as typeof fetch
  const read = await reverseReferencesApi.status(new AbortController().signal)
  assert.equal(read.run, null)
  assert.deepEqual(events, [])
  await assert.rejects(
    reverseReferencesApi.lookup(TARGET, 5, new AbortController().signal),
    /valid item/,
  )
  await assert.rejects(
    reverseReferencesApi.lookup('x', 0, new AbortController().signal),
    /valid item/,
  )
  assert.equal(requests, 1)
})

const tick = () => new Promise<void>((resolve) => setImmediate(resolve))

function heldChange() {
  const held: { release?: (response: Response) => void; body?: unknown } = {}
  globalThis.fetch = (async (input: RequestInfo | URL, init?: RequestInit) => {
    if (String(input) === '/api/auth/session')
      return new Response(
        JSON.stringify({ state: 'authenticated', context_id: 'old', csrf_token: 'synthetic-csrf' }),
        { status: 200 },
      )
    held.body = init?.body
    return new Promise<Response>((resolve) => (held.release = resolve))
  }) as typeof fetch
  return held
}

test('a replaced account withholds a late 401 or success of its pending change from session handling', async () => {
  const sent = parseIndexStatus(status({ run: run({ revision: 0 }) })).run!
  for (const late of [
    new Response(JSON.stringify({ detail: 'expired' }), { status: 401 }),
    new Response(
      JSON.stringify({ outcome: 'advanced', run: run(), checked_at: '2026-10-22T10:02:00Z' }),
      { status: 200 },
    ),
  ]) {
    const events = listen()
    const held = heldChange()
    const abort = new AbortController()
    const pending = reverseReferencesApi.batch('old', sent, abort.signal)
    for (let attempt = 0; attempt < 50 && !held.release; attempt++) await tick()
    assert.ok(held.release, 'the change request was sent')
    assert.deepEqual(JSON.parse(String(held.body)), { run_id: RUN, revision: 0 })
    abort.abort() // The old account's scope is disposed by an account switch or sign-out.
    held.release(late)
    await assert.rejects(pending)
    assert.deepEqual(events, [])
  }
})

test('rebuild and delete answers must describe a fresh run or no run', async () => {
  const sent = parseIndexStatus(status()).run!
  const answer = (body: unknown) => {
    globalThis.fetch = (async (input: RequestInfo | URL) =>
      String(input) === '/api/auth/session'
        ? new Response(
            JSON.stringify({ state: 'authenticated', context_id: 'ctx', csrf_token: 'csrf' }),
            { status: 200 },
          )
        : new Response(JSON.stringify(body), { status: 200 })) as typeof fetch
  }
  listen()
  const signal = new AbortController().signal
  const NEW = '2'.repeat(32)
  // An actual fresh run: revision 0, never saved since it started, and empty.
  const fresh = (overrides: Record<string, unknown> = {}) =>
    run({
      run_id: NEW,
      revision: 0,
      pages_completed: 0,
      sources: { parsed: 0, limited: 0, unsupported: 0, unreadable: 0 },
      edges: 0,
      started_at: '2026-10-22T11:00:00.000001Z',
      updated_at: '2026-10-22T11:00:00.000001+00:00',
      ...overrides,
    })
  answer(status({ run: fresh() }))
  assert.equal((await reverseReferencesApi.rebuild('ctx', sent, signal)).run?.run_id, NEW)
  answer(status({ run: fresh() }))
  assert.equal((await reverseReferencesApi.start('ctx', signal)).run?.revision, 0)
  for (const notFresh of [
    fresh({ run_id: RUN }), // A rebuild that kept the old run.
    fresh({ revision: 1 }),
    fresh({ pages_completed: 1 }),
    fresh({ edges: 1 }),
    fresh({ sources: { parsed: 0, limited: 1, unsupported: 0, unreadable: 0 } }),
    fresh({ sources: { parsed: 0, limited: 0, unsupported: 0, unreadable: 2 } }),
    fresh({ tie_uncertain: true }),
    fresh({ updated_at: '2026-10-22T11:00:00.000002Z' }),
    fresh({ status: 'walk_finished', finished_at: '2026-10-22T11:00:00.000001Z' }),
    fresh({ status: 'blocked', blocked_reason: 'source_cap' }),
    run(), // A nonempty older index.
  ]) {
    answer(status({ run: notFresh }))
    await assert.rejects(reverseReferencesApi.rebuild('ctx', sent, signal), /could not be verified/)
  }
  answer(status({ run: fresh({ edges: 3 }) }))
  await assert.rejects(reverseReferencesApi.start('ctx', signal), /could not be verified/)
  answer(status({ run: null }))
  await assert.rejects(reverseReferencesApi.start('ctx', signal), /could not be verified/)
  answer(status())
  await assert.rejects(reverseReferencesApi.remove('ctx', sent, signal), /could not be verified/)
  answer(status({ run: null }))
  assert.equal((await reverseReferencesApi.remove('ctx', sent, signal)).run, null)
})

test('refresh answers bind the selected source and advance only its index revision, not the walk', () => {
  const sent = parseIndexStatus(status()).run!
  const updated = run({
    revision: 2,
    sources: { parsed: 4, limited: 0, unsupported: 0, unreadable: 0 },
  })
  const answer = { source_id: SOURCE, run: updated, checked_at: '2026-10-22T10:02:00Z' }
  assert.equal(parseRefresh(answer, sent, SOURCE).run.sources.parsed, 4)
  for (const invalid of [
    { ...answer, source_id: TARGET },
    { ...answer, run: { ...updated, revision: 1 } },
    { ...answer, run: { ...updated, run_id: '2'.repeat(32) } },
    { ...answer, run: { ...updated, pages_completed: 2 } },
    { ...answer, run: { ...updated, tie_uncertain: true } },
    {
      ...answer,
      run: { ...updated, sources: { parsed: 5, limited: 0, unsupported: 0, unreadable: 0 } },
    },
    { ...answer, run: { ...updated, status: 'walk_finished', finished_at: updated.updated_at } },
    { ...answer, run: { ...updated, updated_at: '2026-10-22T10:00:01Z' } },
  ])
    assert.throws(() => parseRefresh(invalid, sent, SOURCE), /could not be verified/)
})

test('refresh sends only the selected source and current run with CSRF, and rejects invalid sources before any request', async () => {
  listen()
  const sent = parseIndexStatus(status()).run!
  const calls: { path: string; init?: RequestInit }[] = []
  globalThis.fetch = (async (input: RequestInfo | URL, init?: RequestInit) => {
    const path = String(input)
    calls.push({ path, init })
    return new Response(
      JSON.stringify(
        path === '/api/auth/session'
          ? { state: 'authenticated', context_id: 'ctx', csrf_token: 'synthetic' }
          : { source_id: SOURCE, run: run({ revision: 2 }), checked_at: '2026-10-22T10:02:00Z' },
      ),
      { status: 200 },
    )
  }) as typeof fetch
  const signal = new AbortController().signal
  for (const invalid of ['../x', 'f'.repeat(33), 123 as unknown as string])
    await assert.rejects(
      reverseReferencesApi.refresh('ctx', sent, invalid, signal),
      /valid indexed/,
    )
  assert.equal(calls.length, 0)
  await reverseReferencesApi.refresh('ctx', sent, SOURCE, signal)
  assert.deepEqual(
    calls.map((call) => call.path),
    ['/api/auth/session', '/api/references/index/refresh'],
  )
  const request = calls[1].init!
  assert.equal(request.method, 'POST')
  assert.equal(request.signal, signal)
  assert.equal(new Headers(request.headers).get('X-CSRF-Token'), 'synthetic')
  assert.deepEqual(JSON.parse(String(request.body)), {
    run_id: RUN,
    revision: 1,
    source_id: SOURCE,
  })
})

const URL_TARGET = 'https://service.test/server/rest/services/S/FeatureServer/0'
// The actual server URL-report root shape: no item-ID lookup keys such as target or run_id.
const urlReport = (overrides: Record<string, unknown> = {}) => ({
  target_url: URL_TARGET,
  index: run(),
  matches: report().matches,
  start: 0,
  next_start: null,
  withheld: false,
  partial: false,
  limitations: ['Bounded current source page.'],
  scope: 'Signed-in Portal user synthetic',
  checked_at: '2026-10-22T10:02:00Z',
  ...overrides,
})

test('URL report projection keeps only its own fields when a reply carries extra keys', () => {
  const sent = parseIndexStatus(status()).run!
  const projected = parseUrlReport(
    urlReport({ target: report().target, run_id: RUN, token: 'synthetic' }),
    sent,
    URL_TARGET,
    0,
  )
  assert.deepEqual(Object.keys(projected).sort(), Object.keys(urlReport()).sort())
})

test('both reverse report projections retain an explicit path truncation flag and refuse incoherent flags', () => {
  const sent = parseIndexStatus(status()).run!
  const initial = report().matches[0]
  const parsers = [
    (match: unknown) => parseReport(report({ matches: [match] }), TARGET, 0).matches[0],
    (match: unknown) =>
      parseUrlReport(urlReport({ matches: [match] }), sent, URL_TARGET, 0).matches[0],
  ]
  for (const parse of parsers) {
    const paths = ['$.a.url', '$.b.url', '$.c.url']
    assert.equal(parse({ ...initial, paths, paths_truncated: true }).paths_truncated, true)
    assert.equal(parse({ ...initial, paths, paths_truncated: false }).paths_truncated, false)
    assert.equal(parse(initial).paths_truncated, false)
    for (const patch of [
      { paths_truncated: null },
      { paths_truncated: 'true' },
      { paths_truncated: 1 },
      { paths_truncated: true },
      { state: 'unknown_now', paths: [], paths_truncated: true },
    ])
      assert.throws(() => parse({ ...initial, ...patch }), /could not be verified/)
  }
})

test('reverse report timestamps preserve exact safe integers or null and refuse rounded native values', () => {
  const sent = parseIndexStatus(status()).run!
  for (const modified_ms of [0, Number.MAX_SAFE_INTEGER, null]) {
    const source = { ...item(SOURCE), modified_ms }
    assert.equal(
      parseReport(report({ matches: [{ ...report().matches[0], source }] }), TARGET, 0).matches[0]
        .source.modified_ms,
      modified_ms,
    )
    assert.equal(
      parseUrlReport(
        urlReport({ matches: [{ ...report().matches[0], source }] }),
        sent,
        URL_TARGET,
        0,
      ).matches[0].source.modified_ms,
      modified_ms,
    )
  }
  for (const modified_ms of [Number.MAX_SAFE_INTEGER + 1, -1, true, '1', 1.5]) {
    const matches = [{ ...report().matches[0], source: { ...item(SOURCE), modified_ms } }]
    assert.throws(() => parseReport(report({ matches }), TARGET, 0), /could not be verified/)
    assert.throws(
      () => parseUrlReport(urlReport({ matches }), sent, URL_TARGET, 0),
      /could not be verified/,
    )
  }
})

test('selected addresses must already be canonical raw text; valid distinctions are kept', () => {
  for (const address of [
    URL_TARGET,
    'HTTPS://SERVICE.TEST:443/server/rest/services/S/FeatureServer/0',
    'https://service.test:8443/server/rest/services/S/FeatureServer/0',
    'http://service.test/server/rest/services/S/FeatureServer/0',
    URL_TARGET + '/',
    URL_TARGET.replace('/S/', '/%53/'),
    'https://[::1]:6443/arcgis/rest/services/S/MapServer',
  ])
    assert.equal(validReferenceUrl(address), true, address)
  for (const address of [
    URL_TARGET + '?',
    URL_TARGET + '#',
    'https://service.test:/server/rest/services/S/FeatureServer/0',
    'https://[::1]:/arcgis/rest/services/S/MapServer',
    'https://service.test:0/server/rest/services/S/FeatureServer/0',
    'https://service.test\\server\\rest\\services\\S\\FeatureServer\\0',
    URL_TARGET.replace('/S/', '\\S/'),
    'https:///service.test/server/rest/services/S/FeatureServer/0',
    'https:/service.test/server/rest/services/S/FeatureServer/0',
    'https:service.test/server/rest/services/S/FeatureServer/0',
    'https://@service.test/server/rest/services/S/FeatureServer/0',
  ])
    assert.equal(validReferenceUrl(address), false, address)
})

test('raw dot-segment service suffixes refuse before any session request; canonical addresses stay valid', async () => {
  listen()
  const calls: string[] = []
  globalThis.fetch = (async (input: RequestInfo | URL) => {
    calls.push(String(input))
    return new Response('{}', { status: 200 })
  }) as typeof fetch
  const sent = parseIndexStatus(status()).run!
  const signal = new AbortController().signal
  const service = 'https://service.test/server/rest/services/S'
  // The browser parser would normalize these to a service path; the server refuses the raw text.
  for (const address of [
    `${service}/FeatureServer/0/..`,
    `${service}/FeatureServer/.`,
    `${service}/MapServer/./`,
    `${service}/FeatureServer/0/%2e%2e`,
    `${service}/FeatureServer/%2E`,
  ]) {
    assert.equal(validReferenceUrl(address), false, address)
    await assert.rejects(reverseReferencesApi.lookupUrl('ctx', sent, address, 0, signal))
  }
  assert.deepEqual(calls, [])
  for (const address of [
    URL_TARGET,
    URL_TARGET + '/',
    `${service}/MapServer`,
    'http://service.test:80/server/rest/services/S/FeatureServer/0',
  ])
    assert.equal(validReferenceUrl(address), true, address)
})

test('an invalid page position is not reported as a refused address; address refusals are typed', async () => {
  listen()
  const calls: string[] = []
  globalThis.fetch = (async (input: RequestInfo | URL) => {
    calls.push(String(input))
    return new Response('{}', { status: 200 })
  }) as typeof fetch
  const sent = parseIndexStatus(status()).run!
  const signal = new AbortController().signal
  for (const start of [5, -10, 20010]) {
    const refused = await reverseReferencesApi
      .lookupUrl('ctx', sent, URL_TARGET, start, signal)
      .then(
        () => null,
        (error: unknown) => error,
      )
    assert.ok(refused instanceof Error && !(refused instanceof UrlInputRefused), String(start))
  }
  for (const address of [
    URL_TARGET + '?',
    `${URL_TARGET}/..`,
    'https:///service.test/S/MapServer',
  ]) {
    const refused = await reverseReferencesApi.lookupUrl('ctx', sent, address, 0, signal).then(
      () => null,
      (error: unknown) => error,
    )
    assert.ok(refused instanceof UrlInputRefused, address)
  }
  assert.deepEqual(calls, []) // Neither category sends a session or lookup request.
})

test('raw-invalid and oversized URL checks refuse before any session request; the byte limit itself is sent', async () => {
  listen()
  const calls: { path: string; init?: RequestInit }[] = []
  const sent = parseIndexStatus(status()).run!
  const bytes = (url: string) =>
    new TextEncoder().encode(
      JSON.stringify({ run_id: sent.run_id, revision: sent.revision, url, start: 0 }),
    ).length
  // Independent oracle: the unchanged server wire contract (BrowserBoundary.MAX_JSON_BYTES, 8192
  // bytes) — deliberately not the production constant under test.
  const WIRE_LIMIT = 8192
  // A valid address with fewer than 4096 scalars whose exact request body hits the 8192-byte cap.
  const address = (accents: number, ascii: number) =>
    `https://service.test/${'a'.repeat(ascii)}${'é'.repeat(accents)}/FeatureServer`
  const remaining = WIRE_LIMIT - bytes(address(0, 0))
  const atLimit = address(Math.floor(remaining / 2), remaining % 2)
  const overLimit = address(Math.floor(remaining / 2), (remaining % 2) + 1)
  assert.equal(bytes(atLimit), 8192)
  assert.equal(bytes(overLimit), 8193)
  assert.ok(Array.from(overLimit).length <= 4096 && validReferenceUrl(overLimit))
  globalThis.fetch = (async (input: RequestInfo | URL, init?: RequestInit) => {
    const path = String(input)
    calls.push({ path, init })
    return new Response(
      JSON.stringify(
        path === '/api/auth/session'
          ? { state: 'authenticated', context_id: 'ctx', csrf_token: 'synthetic' }
          : urlReport({ target_url: atLimit }),
      ),
      { status: 200 },
    )
  }) as typeof fetch
  const signal = new AbortController().signal
  for (const url of [
    URL_TARGET + '?',
    URL_TARGET + '#',
    URL_TARGET.replace('https://', 'https:///'),
  ])
    await assert.rejects(reverseReferencesApi.lookupUrl('ctx', sent, url, 0, signal))
  await assert.rejects(
    reverseReferencesApi.lookupUrl('ctx', sent, overLimit, 0, signal),
    /8,192-byte limit\. Nothing was sent\./,
  )
  // The size refusal is a typed local address refusal, not an HTTP exchange.
  await assert.rejects(
    reverseReferencesApi.lookupUrl('ctx', sent, overLimit, 0, signal),
    UrlInputRefused,
  )
  assert.equal(calls.length, 0) // Not even the session read was made.
  await reverseReferencesApi.lookupUrl('ctx', sent, atLimit, 0, signal)
  assert.deepEqual(
    calls.map((call) => call.path),
    ['/api/auth/session', '/api/references/url-lookup'],
  )
  assert.equal(calls[1].init?.method, 'POST')
  assert.equal(new Headers(calls[1].init?.headers).get('X-CSRF-Token'), 'synthetic')
  assert.equal(new TextEncoder().encode(String(calls[1].init?.body)).length, WIRE_LIMIT)
  assert.deepEqual(JSON.parse(String(calls[1].init?.body)), {
    run_id: RUN,
    revision: 1,
    url: atLimit,
    start: 0,
  })
})

test('URL reports bind the exact address, source page, run and revision and accept only positive observations', () => {
  const sent = parseIndexStatus(status()).run!
  assert.equal(parseUrlReport(urlReport(), sent, URL_TARGET, 0).matches.length, 1)
  const positive = (urlReport().matches as ReturnType<typeof report>['matches'])[0]
  const validAstral = { ...positive, source: { ...positive.source, title: '😀'.repeat(1024) } }
  assert.equal(
    parseUrlReport(urlReport({ matches: [validAstral] }), sent, URL_TARGET, 0).matches[0].source
      .title,
    validAstral.source.title,
  )
  for (const bad of [
    { target_url: URL_TARGET + '/' },
    { index: run({ revision: 2 }) },
    { index: null },
    { start: 10 },
    { next_start: 20 },
    { next_start: 20010 },
    { limitations: [] },
    { matches: [positive, positive] },
    { matches: [{ ...positive, state: 'unknown_now', paths: [] }] },
    { matches: [{ ...positive, source: { ...positive.source, title: '\ud800' } }] },
  ])
    assert.throws(() => parseUrlReport(urlReport(bad), sent, URL_TARGET, 0))
})

test('an explicit URL check sends a protected same-account POST and records no session activity', async () => {
  const events = listen()
  const calls: { path: string; init?: RequestInit }[] = []
  globalThis.fetch = (async (input: RequestInfo | URL, init?: RequestInit) => {
    const path = String(input)
    calls.push({ path, init })
    return new Response(
      JSON.stringify(
        path === '/api/auth/session'
          ? { state: 'authenticated', context_id: 'ctx', csrf_token: 'synthetic' }
          : urlReport(),
      ),
      { status: 200 },
    )
  }) as typeof fetch
  const sent = parseIndexStatus(status()).run!
  const signal = new AbortController().signal
  for (const url of [
    URL_TARGET + '?token=secret',
    'https://user:pass@service.test/S/FeatureServer',
    '/S/FeatureServer',
    URL_TARGET + '\n',
  ])
    await assert.rejects(reverseReferencesApi.lookupUrl('ctx', sent, url, 0, signal))
  await assert.rejects(reverseReferencesApi.lookupUrl('ctx', sent, URL_TARGET, 1, signal))
  assert.equal(calls.length, 0)
  await reverseReferencesApi.lookupUrl('ctx', sent, URL_TARGET, 0, signal)
  assert.deepEqual(
    calls.map((call) => call.path),
    ['/api/auth/session', '/api/references/url-lookup'],
  )
  assert.equal(calls[1].init?.method, 'POST')
  assert.equal(new Headers(calls[1].init?.headers).get('X-CSRF-Token'), 'synthetic')
  assert.deepEqual(JSON.parse(String(calls[1].init?.body)), {
    run_id: RUN,
    revision: 1,
    url: URL_TARGET,
    start: 0,
  })
  assert.deepEqual(events, [])
})

test('late URL answers from a disposed account never dispatch session expiry or publish results', async () => {
  const events = listen()
  const held = heldChange()
  const abort = new AbortController()
  const pending = reverseReferencesApi.lookupUrl(
    'old',
    parseIndexStatus(status()).run!,
    URL_TARGET,
    0,
    abort.signal,
  )
  for (let attempt = 0; attempt < 50 && !held.release; attempt++) await tick()
  assert.ok(held.release)
  abort.abort()
  held.release(new Response(JSON.stringify({ detail: 'expired' }), { status: 401 }))
  await assert.rejects(pending)
  assert.deepEqual(events, [])
})
