import assert from 'node:assert/strict'
import { test, type TestContext } from 'node:test'
import { logDebugApi, type LogDebugPreview, type LogDebugStatus } from '../src/api/log-debug.ts'

const id = 'a'.repeat(32)
const trace = 'b'.repeat(32)
const context = 'original-context'
const base = '/api/monitoring/log-debug'
const at = '2026-10-15T12:00:00Z'
const expires = '2026-10-15T12:02:00Z'
const updated = '2026-10-15T12:00:01Z'
const due = '2026-10-15T12:15:00Z'
const privateSentinel = 'PRIVATE_NATIVE_PATH_OR_TOKEN_SENTINEL'
const session = {
  state: 'authenticated',
  context_id: context,
  csrf_token: 'fresh-csrf',
  identity: { username: 'alice' },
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

function preview(source = 'Portal'): LogDebugPreview {
  return {
    id,
    source,
    captured_at: at,
    created_at: at,
    expires_at: expires,
    previous_level: 'OFF',
    requested_level: 'FINE',
    window_seconds: 900,
    max_log_file_age_days: 0,
    max_error_reports_count: source === 'Portal' ? null : 0,
    directory_preserved: true,
    restoration_required: true,
    impact: source === 'Portal' ? 'Portal-wide logging change' : 'Server-site-wide logging change',
  }
}

function status(source = 'Portal'): LogDebugStatus {
  return {
    id,
    source,
    state: 'active',
    captured_at: at,
    created_at: at,
    expires_at: expires,
    updated_at: updated,
    previous_level: 'OFF',
    requested_level: 'FINE',
    restore_due_at: due,
    overdue: false,
    original_attempt: 'reported',
    restoration_attempt: 'not_started',
    evidence_code: 'fine_confirmed',
    evidence_at: updated,
    current_level: 'FINE',
    manual_required: false,
    recovery_failure_count: 0,
    next_check_at: null,
    recovery_block_reason: null,
  }
}

test('logging mutations refresh exact session context and CSRF; fixed status reads have no activity', async (t) => {
  const events = browser(t)
  const calls: { path: string; options: RequestInit }[] = []
  let csrf = 0
  t.mock.method(globalThis, 'fetch', async (path: string, options: RequestInit) => {
    calls.push({ path, options })
    if (path === '/api/auth/session')
      return Response.json({ ...session, csrf_token: `fresh-${++csrf}` })
    const body = path.endsWith('/previews') ? preview('hosting') : status('hosting')
    return Response.json(body, {
      headers: options.method === 'GET' ? {} : { 'X-Console-Trace-Id': trace },
    })
  })
  const controller = new AbortController()
  const signal = controller.signal
  assert.deepEqual(await logDebugApi.preview(context, 'hosting', signal), {
    data: preview('hosting'),
    traceId: trace,
  })
  assert.deepEqual(await logDebugApi.apply(context, id, 'hosting', signal), {
    data: status('hosting'),
    traceId: trace,
  })
  assert.deepEqual(await logDebugApi.recheck(context, id, 'hosting', signal), {
    data: status('hosting'),
    traceId: trace,
  })
  assert.deepEqual(await logDebugApi.status(id, 'hosting', signal), {
    data: status('hosting'),
    traceId: null,
  })
  assert.equal(calls.length, 7)
  const writes = calls.filter((call) => call.options.method === 'POST')
  assert.deepEqual(
    writes.map((call) => call.path),
    [`${base}/previews`, `${base}/${id}/apply`, `${base}/${id}/recheck`],
  )
  assert.deepEqual(
    writes.map((call) => JSON.parse(call.options.body as string)),
    [{ source: 'hosting' }, {}, {}],
  )
  assert.deepEqual(
    writes.map((call) => new Headers(call.options.headers).get('X-CSRF-Token')),
    ['fresh-1', 'fresh-2', 'fresh-3'],
  )
  for (const call of calls) {
    assert.ok(call.options.signal instanceof AbortSignal)
    assert.equal(call.options.credentials, 'same-origin')
    const headers = new Headers(call.options.headers)
    assert.equal(headers.get('X-Console-Request'), '1')
    assert.equal(headers.get('Authorization'), null)
    assert.equal(headers.get('Cookie'), null)
  }
  const read = calls.at(-1)!
  assert.equal(read.path, `${base}/${id}`)
  assert.equal(read.options.body, undefined)
  assert.equal(new Headers(read.options.headers).get('X-CSRF-Token'), null)
  assert.deepEqual(events, ['console-content-read', 'console-content-read', 'console-content-read'])
  // GET reads combine the caller signal with a 15 s timeout while mutations
  // keep it raw; every captured signal must still abort with the caller.
  controller.abort()
  for (const call of calls) assert.equal(call.options.signal?.aborted, true)
})

test('unsupported aliases and noncanonical action IDs cannot become requests or auth lookups', async (t) => {
  browser(t)
  let calls = 0
  t.mock.method(globalThis, 'fetch', async () => {
    calls++
    throw new Error('Unexpected fetch')
  })
  const signal = new AbortController().signal
  for (const source of [
    '',
    'https://foreign.invalid',
    '../Portal',
    'Hosting',
    'a'.repeat(49),
    undefined as unknown as string,
  ]) {
    await assert.rejects(logDebugApi.preview(context, source, signal))
    await assert.rejects(logDebugApi.apply(context, id, source, signal))
    await assert.rejects(logDebugApi.status(id, source, signal))
    await assert.rejects(logDebugApi.recheck(context, id, source, signal))
  }
  for (const actionId of [
    '',
    'A'.repeat(32),
    '../apply',
    'https://foreign.invalid',
    undefined as unknown as string,
  ]) {
    await assert.rejects(logDebugApi.apply(context, actionId, 'Portal', signal))
    await assert.rejects(logDebugApi.status(actionId, 'Portal', signal))
    await assert.rejects(logDebugApi.recheck(context, actionId, 'Portal', signal))
  }
  assert.equal(calls, 0)
})

test('account drift, signout and malformed CSRF prevent a mutation after the single session check', async (t) => {
  const events = browser(t)
  let body: object = session
  const paths: string[] = []
  t.mock.method(globalThis, 'fetch', async (path: string) => {
    paths.push(path)
    assert.equal(path, '/api/auth/session')
    return Response.json(body)
  })
  for (const change of [
    { context_id: 'changed-context' },
    { state: 'anonymous' },
    { state: 'expired' },
    { csrf_token: 'bad\r\nheader' },
  ]) {
    body = { ...session, ...change }
    await assert.rejects(logDebugApi.preview(context, 'Portal', new AbortController().signal))
  }
  assert.equal(paths.length, 4)
  assert.deepEqual(events, ['console-session-expired', 'console-session-expired'])
})

test('401 status and mutation failures expire the session without retries or activity', async (t) => {
  const events = browser(t)
  const paths: string[] = []
  t.mock.method(globalThis, 'fetch', async (path: string) => {
    paths.push(path)
    return path === '/api/auth/session'
      ? Response.json(session)
      : Response.json({ detail: 'Sign in again.' }, { status: 401 })
  })
  const signal = new AbortController().signal
  await assert.rejects(logDebugApi.status(id, 'Portal', signal), /Sign in again/)
  await assert.rejects(logDebugApi.apply(context, id, 'Portal', signal), /Sign in again/)
  assert.deepEqual(paths, [`${base}/${id}`, '/api/auth/session', `${base}/${id}/apply`])
  assert.deepEqual(events, ['console-session-expired', 'console-session-expired'])
})

test('abort before preflight or while refreshing the session cannot send a mutation', async (t) => {
  browser(t)
  const controller = new AbortController()
  let calls = 0
  t.mock.method(globalThis, 'fetch', async () => {
    calls++
    controller.abort()
    return Response.json(session)
  })
  const already = new AbortController()
  already.abort()
  await assert.rejects(logDebugApi.preview(context, 'Portal', already.signal), {
    name: 'AbortError',
  })
  await assert.rejects(logDebugApi.status(id, 'Portal', already.signal), { name: 'AbortError' })
  assert.equal(calls, 0)
  await assert.rejects(logDebugApi.apply(context, id, 'Portal', controller.signal), {
    name: 'AbortError',
  })
  assert.equal(calls, 1)
})

test('an abort during the one native action request stays cancelled and never triggers replay', async (t) => {
  browser(t)
  const controller = new AbortController()
  let reached = () => {}
  const began = new Promise<void>((resolve) => {
    reached = resolve
  })
  let posts = 0
  t.mock.method(globalThis, 'fetch', async (path: string, options: RequestInit) => {
    if (path === '/api/auth/session') return Response.json(session)
    posts++
    return new Promise<Response>((_resolve, reject) => {
      options.signal!.addEventListener(
        'abort',
        () => reject(new DOMException('Aborted', 'AbortError')),
        { once: true },
      )
      reached()
    })
  })
  const pending = logDebugApi.apply(context, id, 'Portal', controller.signal)
  const refused = assert.rejects(pending, { name: 'AbortError' })
  await began
  controller.abort()
  await refused
  assert.equal(posts, 1)
})

test('invalid response identity, certainty, timestamps or private extras are withheld with a fixed message', async (t) => {
  browser(t)
  let body: object = status()
  let calls = 0
  t.mock.method(globalThis, 'fetch', async () => {
    calls++
    return Response.json(body)
  })
  const signal = new AbortController().signal
  for (const change of [
    { id: 'f'.repeat(32) },
    { source: 'hosting' },
    { original_attempt: 'maybe' },
    { restoration_attempt: 'unrecorded' },
    { updated_at: '2026-10-15T12:00:01' },
    { expires_at: '2026-10-15T12:02:01Z' },
    { evidence_at: '2026-10-15T12:01:00Z' },
    { recovery_failure_count: true },
    { restore_due_at: null },
    {
      state: 'restored',
      original_attempt: 'unknown',
      current_level: 'OFF',
      evidence_code: 'baseline_confirmed',
    },
    { state: 'restored', evidence_code: 'baseline_confirmed', current_level: 'FINE' },
    { original_attempt: 'unknown', manual_required: false },
    { evidence_code: null, evidence_at: null },
    { manual_required: true, next_check_at: due },
    { token: privateSentinel },
    { logDir: privateSentinel },
    { trace_id: trace },
  ]) {
    body = { ...status(), ...change }
    await assert.rejects(logDebugApi.status(id, 'Portal', signal), (error: Error) => {
      assert.match(error.message, /valid evidence/)
      assert.ok(!error.message.includes(privateSentinel))
      return true
    })
  }
  assert.equal(calls, 17)
})

test('preview response validates the fixed FINE window, preservation, zero values and selected source', async (t) => {
  browser(t)
  let body: object = preview()
  t.mock.method(globalThis, 'fetch', async (path: string) =>
    path === '/api/auth/session' ? Response.json(session) : Response.json(body),
  )
  const signal = new AbortController().signal
  assert.deepEqual((await logDebugApi.preview(context, 'Portal', signal)).data, preview())
  for (const change of [
    { window_seconds: 600 },
    { requested_level: 'DEBUG' },
    { previous_level: 'FINE' },
    { directory_preserved: false },
    { restoration_required: false },
    { max_log_file_age_days: '0' },
    { max_error_reports_count: 0 },
    { source: 'hosting' },
    { impact: 'Server-site-wide logging change' },
  ]) {
    body = { ...preview(), ...change }
    await assert.rejects(logDebugApi.preview(context, 'Portal', signal), /valid evidence/)
  }
})

test('stored and immediate evidence retain unknown, pending, conflicted and terminal distinctions', async (t) => {
  browser(t)
  const observed = status()
  let body: LogDebugStatus = observed
  t.mock.method(globalThis, 'fetch', async () => Response.json(body))
  const cases: LogDebugStatus[] = [
    observed,
    {
      ...observed,
      state: 'needs_recheck',
      original_attempt: 'unknown',
      evidence_code: null,
      evidence_at: null,
      current_level: null,
      manual_required: true,
    },
    {
      ...observed,
      state: 'dispatching',
      original_attempt: 'unrecorded',
      evidence_code: null,
      evidence_at: null,
      current_level: null,
    },
    {
      ...observed,
      state: 'restoring',
      restoration_attempt: 'unrecorded',
      updated_at: '2026-10-15T12:15:01Z',
      evidence_code: null,
      evidence_at: null,
      current_level: null,
      overdue: true,
      manual_required: true,
    },
    {
      ...observed,
      state: 'restore_recheck',
      restoration_attempt: 'unknown',
      updated_at: '2026-10-15T12:15:01Z',
      evidence_code: null,
      evidence_at: null,
      current_level: null,
      manual_required: true,
    },
    {
      ...observed,
      state: 'conflict',
      evidence_code: 'level_conflict',
      current_level: 'INFO',
      manual_required: true,
    },
    {
      ...observed,
      state: 'restored',
      restoration_attempt: 'reported',
      updated_at: '2026-10-15T12:15:01Z',
      evidence_at: '2026-10-15T12:15:01Z',
      evidence_code: 'baseline_confirmed',
      current_level: 'OFF',
    },
    {
      ...observed,
      state: 'not_applied',
      original_attempt: 'not_started',
      evidence_code: null,
      evidence_at: null,
      current_level: null,
      updated_at: expires,
    },
  ]
  for (const candidate of cases) {
    body = candidate
    assert.deepEqual(
      (await logDebugApi.status(id, 'Portal', new AbortController().signal)).data,
      candidate,
    )
  }
})

test('browser millisecond timestamps preserve valid last-microsecond reservations', async (t) => {
  browser(t)
  const body = {
    ...status(),
    captured_at: '2026-10-15T12:00:00.000100Z',
    created_at: '2026-10-15T12:00:00.000100Z',
    expires_at: '2026-10-15T12:02:00.000100Z',
    updated_at: '2026-10-15T12:02:00.000099Z',
    evidence_at: '2026-10-15T12:02:00.000099Z',
    restore_due_at: '2026-10-15T12:17:00.000099Z',
  }
  t.mock.method(globalThis, 'fetch', async () => Response.json(body))
  assert.deepEqual(
    (await logDebugApi.status(id, 'Portal', new AbortController().signal)).data,
    body,
  )
})

test('only valid trace headers become links; network and non-JSON gateway failures never invite replay', async (t) => {
  browser(t)
  let reference: string | null = 'C'.repeat(32)
  let mode = 'ok'
  let posts = 0
  t.mock.method(globalThis, 'fetch', async (path: string) => {
    if (path === '/api/auth/session') return Response.json(session)
    posts++
    if (mode === 'network') throw new TypeError('Synthetic network failure')
    if (mode === 'gateway') return new Response('<html>Gateway failure</html>', { status: 502 })
    return Response.json(status(), {
      headers: reference === null ? {} : { 'x-console-trace-id': reference },
    })
  })
  const signal = new AbortController().signal
  for (reference of ['C'.repeat(32), 'https://private.invalid/trace', null, trace]) {
    const result = await logDebugApi.apply(context, id, 'Portal', signal)
    assert.equal(result.traceId, reference === trace ? trace : null)
  }
  mode = 'gateway'
  await assert.rejects(
    logDebugApi.apply(context, id, 'Portal', signal),
    /Read its saved status before taking another action/,
  )
  mode = 'network'
  await assert.rejects(
    logDebugApi.apply(context, id, 'Portal', signal),
    /Synthetic network failure/,
  )
  assert.equal(posts, 6)
})
