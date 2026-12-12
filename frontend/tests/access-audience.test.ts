import assert from 'node:assert/strict'
import { test } from 'node:test'
import { QueryClient } from '@tanstack/react-query'
import type { AuthStatus } from '../src/api/auth-types.ts'
import {
  accessSelection,
  canInvestigateAudience,
  publicAccessSelection,
  readAccessForAudience,
  resolveAccessAudience,
} from '../src/features/access/audience.ts'
import { purgeSessionQueries } from '../src/features/auth/session-cache.ts'

const ITEM = 'a'.repeat(32)
const OTHER = 'b'.repeat(32)

function signedIn(username: string, context = `${username}-context`): AuthStatus {
  return {
    state: 'authenticated',
    context_id: context,
    identity: { username, full_name: username, role: 'org_user', org_id: 'synthetic-org' },
    csrf_token: 'synthetic-csrf',
    portal_url: 'https://portal.invalid',
    expires_at: '2026-10-10T23:00:00Z',
    idle_timeout_minutes: 15,
  }
}

function browserWindow(t: { after: (fn: () => void) => void }) {
  const previous = Object.getOwnPropertyDescriptor(globalThis, 'window')
  Object.defineProperty(globalThis, 'window', { configurable: true, value: new EventTarget() })
  t.after(() =>
    previous
      ? Object.defineProperty(globalThis, 'window', previous)
      : Reflect.deleteProperty(globalThis, 'window'),
  )
}

test('opening an item sends the verified signed-in username rather than an implicit public request', async (t) => {
  browserWindow(t)
  const calls: { path: string; options: RequestInit }[] = []
  t.mock.method(globalThis, 'fetch', async (path: string, options: RequestInit) => {
    calls.push({ path, options })
    return Response.json({ audience: 'named_user', username: 'alice' })
  })
  const audience = resolveAccessAudience(new URLSearchParams({ item: ITEM }), signedIn('alice'))
  const controller = new AbortController()
  const signal = controller.signal
  const report = await readAccessForAudience(ITEM, audience, signal)
  assert.equal(report.audience, 'named_user')
  assert.equal(report.username, 'alice')
  assert.equal(calls.length, 1)
  assert.equal(calls[0].path, `/api/access/${ITEM}?username=alice`)
  // The fetch signal is the caller signal combined with a 15 s timeout, so
  // it is a distinct object that must still abort when the caller aborts.
  controller.abort()
  assert.equal(calls[0].options.signal?.aborted, true)
  assert.equal(calls[0].options.body, undefined)
  assert.equal(new Headers(calls[0].options.headers).get('X-Console-Request'), '1')
  assert.equal(new Headers(calls[0].options.headers).get('Authorization'), null)
})

test('unverified, expired and anonymous identities never silently inspect the public audience', (t) => {
  const calls: string[] = []
  t.mock.method(globalThis, 'fetch', async (path: string) => {
    calls.push(path)
    return Response.json({})
  })
  const authenticated = signedIn('alice')
  const statuses: (AuthStatus | undefined)[] = [
    undefined,
    { ...authenticated, state: 'anonymous' },
    { ...authenticated, state: 'expired' },
    { ...authenticated, identity: null },
    { ...authenticated, identity: { ...authenticated.identity!, username: '   ' } },
  ]
  for (const status of statuses) {
    for (const params of [new URLSearchParams(), new URLSearchParams({ username: 'reader' })]) {
      const audience = resolveAccessAudience(params, status)
      assert.equal(canInvestigateAudience(audience), false)
      assert.throws(
        () => readAccessForAudience(ITEM, audience, new AbortController().signal),
        /Choose a user/,
      )
    }
  }
  assert.deepEqual(calls, [])
})

test('item choices and empty advanced usernames preserve the named subject through actual requests', async (t) => {
  browserWindow(t)
  const paths: string[] = []
  t.mock.method(globalThis, 'fetch', async (path: string) => {
    paths.push(path)
    return Response.json({})
  })
  const status = signedIn('operator')
  const subject = 'DOMAIN\\name+team@example.test'
  const current = resolveAccessAudience(
    new URLSearchParams({ item: ITEM, username: subject }),
    status,
  )
  for (const entered of ['', '   ']) {
    const selected = accessSelection(OTHER, entered, current)
    assert.deepEqual(Object.fromEntries(selected), { item: OTHER, username: subject })
    await readAccessForAudience(
      OTHER,
      resolveAccessAudience(selected, status),
      new AbortController().signal,
    )
  }
  for (const path of paths) {
    const url = new URL(path, 'http://console.invalid')
    assert.equal(url.pathname, `/api/access/${OTHER}`)
    assert.deepEqual(Object.fromEntries(url.searchParams), { username: subject })
  }
  const nextUser = accessSelection(OTHER, ' another.user ', current)
  await readAccessForAudience(
    OTHER,
    resolveAccessAudience(nextUser, status),
    new AbortController().signal,
  )
  assert.equal(
    new URL(paths[2], 'http://console.invalid').searchParams.get('username'),
    'another.user',
  )
})

test('blank URL usernames use the verified account while an explicitly chosen public audience has no username', async (t) => {
  browserWindow(t)
  const paths: string[] = []
  t.mock.method(globalThis, 'fetch', async (path: string) => {
    paths.push(path)
    return Response.json({})
  })
  const status = signedIn('alice')
  const anonymous: AuthStatus = { ...status, state: 'anonymous', identity: null }
  for (const username of ['', '   ']) {
    const selected = resolveAccessAudience(new URLSearchParams({ item: ITEM, username }), status)
    await readAccessForAudience(ITEM, selected, new AbortController().signal)
  }
  const publicParams = publicAccessSelection(ITEM)
  assert.deepEqual(Object.fromEntries(publicParams), { item: ITEM, audience: 'public' })
  const audience = resolveAccessAudience(publicParams, anonymous)
  await readAccessForAudience(ITEM, audience, new AbortController().signal)
  const changedItem = accessSelection(OTHER, '', audience)
  assert.deepEqual(Object.fromEntries(changedItem), { item: OTHER, audience: 'public' })
  await readAccessForAudience(
    OTHER,
    resolveAccessAudience(changedItem, anonymous),
    new AbortController().signal,
  )
  assert.deepEqual(paths, [
    `/api/access/${ITEM}?username=alice`,
    `/api/access/${ITEM}?username=alice`,
    `/api/access/${ITEM}`,
    `/api/access/${OTHER}`,
  ])
  const namedAgain = accessSelection(OTHER, 'alice', audience)
  assert.deepEqual(Object.fromEntries(namedAgain), { item: OTHER, username: 'alice' })
})

test('URL navigation resolves explicit users and public selections without stale local audience state', () => {
  const status = signedIn('alice')
  assert.deepEqual(resolveAccessAudience(new URLSearchParams(), status), {
    kind: 'named',
    username: 'alice',
  })
  assert.deepEqual(resolveAccessAudience(new URLSearchParams({ username: 'bob' }), status), {
    kind: 'named',
    username: 'bob',
  })
  assert.deepEqual(resolveAccessAudience(publicAccessSelection(ITEM), status), {
    kind: 'public',
    username: '',
  })
  assert.deepEqual(resolveAccessAudience(new URLSearchParams(), status), {
    kind: 'named',
    username: 'alice',
  })
})

test('invalid explicit audience choices cannot become public requests', (t) => {
  const paths: string[] = []
  t.mock.method(globalThis, 'fetch', async (path: string) => {
    paths.push(path)
    return Response.json({})
  })
  for (const query of [
    'audience=unknown',
    'audience=public&username=reader',
    'audience=public&audience=public',
    'username=alice&username=bob',
  ]) {
    const audience = resolveAccessAudience(new URLSearchParams(query), signedIn('operator'))
    assert.equal(audience.kind, 'invalid')
    assert.throws(() => readAccessForAudience(ITEM, audience, new AbortController().signal))
  }
  assert.deepEqual(paths, [])
})

test('nonblank invalid usernames still reach the fixed API and preserve its genuine validation error', async (t) => {
  browserWindow(t)
  const username = 'x'.repeat(129)
  const paths: string[] = []
  t.mock.method(globalThis, 'fetch', async (path: string) => {
    paths.push(path)
    return Response.json({ detail: 'Enter a valid Portal username.' }, { status: 422 })
  })
  const audience = resolveAccessAudience(new URLSearchParams({ username }), signedIn('operator'))
  await assert.rejects(
    readAccessForAudience(ITEM, audience, new AbortController().signal),
    /valid Portal username/,
  )
  assert.equal(paths.length, 1)
  assert.equal(new URL(paths[0], 'http://console.invalid').searchParams.get('username'), username)
})

test('account change aborts an actual pending named-user read and resolves the new verified default', async (t) => {
  browserWindow(t)
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  t.after(() => client.clear())
  const first = signedIn('alice')
  const second = signedIn('bob')
  const firstAudience = resolveAccessAudience(new URLSearchParams({ item: ITEM }), first)
  const oldKey = ['access', first.context_id, ITEM, firstAudience.kind, firstAudience.username]
  let begin: () => void = () => {}
  const started = new Promise<void>((resolve) => {
    begin = resolve
  })
  let aborted = false
  const paths: string[] = []
  t.mock.method(globalThis, 'fetch', async (path: string, options: RequestInit) => {
    paths.push(path)
    if (paths.length > 1) return Response.json({ audience: 'named_user', username: 'bob' })
    return new Promise<Response>((_resolve, reject) => {
      options.signal?.addEventListener(
        'abort',
        () => {
          aborted = true
          reject(new Error('Synthetic cancellation'))
        },
        { once: true },
      )
      begin()
    })
  })
  const pending = client.fetchQuery({
    queryKey: oldKey,
    queryFn: ({ signal }) => readAccessForAudience(ITEM, firstAudience, signal),
  })
  const refused = assert.rejects(pending)
  await started
  await purgeSessionQueries(client, second)
  await refused
  assert.equal(aborted, true)
  assert.equal(client.getQueryCache().find({ queryKey: oldKey, exact: true }), undefined)
  const next = resolveAccessAudience(new URLSearchParams({ item: ITEM }), second)
  const result = await client.fetchQuery({
    queryKey: ['access', second.context_id, ITEM, next.kind, next.username],
    queryFn: ({ signal }) => readAccessForAudience(ITEM, next, signal),
  })
  assert.equal(result.username, 'bob')
  assert.deepEqual(paths, [
    `/api/access/${ITEM}?username=alice`,
    `/api/access/${ITEM}?username=bob`,
  ])
  const ended: AuthStatus = { ...second, state: 'expired', identity: null }
  await purgeSessionQueries(client, ended)
  assert.equal(client.getQueryCache().findAll({ queryKey: ['access'] }).length, 0)
  assert.equal(
    canInvestigateAudience(resolveAccessAudience(new URLSearchParams({ item: ITEM }), ended)),
    false,
  )
})
