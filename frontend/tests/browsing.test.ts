import assert from 'node:assert/strict'
import { test } from 'node:test'
import { QueryClient } from '@tanstack/react-query'
import { directoryApi, userDetailUrl } from '../src/api/directory.ts'
import { contentApi } from '../src/api/content.ts'
import { purgeSessionQueries } from '../src/features/auth/session-cache.ts'

function browserWindow(t: { after: (fn: () => void) => void }) {
  const previous = Object.getOwnPropertyDescriptor(globalThis, 'window')
  Object.defineProperty(globalThis, 'window', { configurable: true, value: new EventTarget() })
  t.after(() =>
    previous
      ? Object.defineProperty(globalThis, 'window', previous)
      : Reflect.deleteProperty(globalThis, 'window'),
  )
}

test('blank browsing reads first pages without requiring a search term and preserves the request signal', async (t) => {
  browserWindow(t)
  const calls: { path: string; options: RequestInit }[] = []
  t.mock.method(globalThis, 'fetch', async (path: string, options: RequestInit) => {
    calls.push({ path, options })
    return Response.json({ users: [], groups: [], items: [], total: 0, start: 1, next_start: -1 })
  })
  const controller = new AbortController()
  const signal = controller.signal
  await directoryApi.users(new URLSearchParams(), signal)
  await directoryApi.groups(new URLSearchParams(), signal)
  await contentApi.search(new URLSearchParams(), signal)
  assert.deepEqual(
    calls.map((call) => call.path),
    ['/api/users?num=20', '/api/groups?num=20', '/api/content?num=20'],
  )
  controller.abort()
  for (const call of calls) {
    assert.equal(call.options.signal?.aborted, true)
    assert.equal(new Headers(call.options.headers).get('X-Console-Request'), '1')
    assert.equal(call.options.body, undefined)
  }
})

test('directory pages preserve sorting and filters while content drops unrelated selection and credential parameters', async (t) => {
  browserWindow(t)
  const paths: string[] = []
  t.mock.method(globalThis, 'fetch', async (path: string) => {
    paths.push(path)
    return Response.json({})
  })
  const signal = new AbortController().signal
  const params = new URLSearchParams({
    q: 'Planning staff',
    start: '21',
    sort: 'created',
    order: 'desc',
    num: '5000',
    token: 'synthetic-untrusted',
    url: 'https://foreign.invalid',
  })
  await directoryApi.users(params, signal)
  await directoryApi.groups(params, signal)
  await directoryApi.members('a'.repeat(32), params, signal)
  const selected = new URLSearchParams({
    q: 'Parcels',
    owner: 'alice',
    sharing: 'shared',
    item_type: 'Feature Service',
    start: '21',
    username: 'bob',
    token: 'synthetic-untrusted',
    endpoint: 'https://foreign.invalid',
  })
  await contentApi.search(selected, signal)
  for (const path of paths.slice(0, 2)) {
    const query = new URL(path, 'http://console.test').searchParams
    assert.deepEqual(Object.fromEntries(query), {
      q: 'Planning staff',
      start: '21',
      sort: 'created',
      order: 'desc',
      num: '20',
    })
  }
  assert.deepEqual(Object.fromEntries(new URL(paths[2], 'http://console.test').searchParams), {
    q: 'Planning staff',
    start: '21',
    num: '20',
  })
  assert.deepEqual(Object.fromEntries(new URL(paths[3], 'http://console.test').searchParams), {
    q: 'Parcels',
    owner: 'alice',
    item_type: 'Feature Service',
    sharing: 'shared',
    start: '21',
    num: '20',
  })
})

test('choosing a named account encodes one username without widening the fixed access route', async (t) => {
  browserWindow(t)
  const calls: string[] = []
  t.mock.method(globalThis, 'fetch', async (path: string) => {
    calls.push(path)
    return Response.json({})
  })
  const username = 'DOMAIN\\name+team@example.test'
  const id = 'b'.repeat(32)
  await contentApi.access(id, username, new AbortController().signal)
  assert.equal(new URL(calls[0], 'http://console.test').pathname, `/api/access/${id}`)
  assert.deepEqual(Object.fromEntries(new URL(calls[0], 'http://console.test').searchParams), {
    username,
  })
  assert.deepEqual(
    Object.fromEntries(new URL(userDetailUrl(username), 'http://console.test').searchParams),
    { username },
  )
})

test('account change cancels an actual pending privilege read and removes directory, chooser and access evidence', async (t) => {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  t.after(() => client.clear())
  const key = ['user', 'old-context', 'alice']
  const groups = ['groups', 'old-context', '']
  const items = ['content', 'old-context', '']
  const access = ['access', 'old-context', 'b'.repeat(32), 'alice']
  const keep = ['users', 'new-context', '']
  client.setQueryData(groups, { groups: [] })
  client.setQueryData(items, { items: [] })
  client.setQueryData(access, { verdict: 'incomplete' })
  client.setQueryData(keep, { users: [] })
  let begin: () => void = () => {}
  const started = new Promise<void>((resolve) => {
    begin = resolve
  })
  let aborted = false
  t.mock.method(
    globalThis,
    'fetch',
    async (_path: string, options: RequestInit) =>
      new Promise<Response>((_resolve, reject) => {
        options.signal?.addEventListener(
          'abort',
          () => {
            aborted = true
            reject(new Error('Synthetic cancellation'))
          },
          { once: true },
        )
        begin()
      }),
  )
  const pending = client.fetchQuery({
    queryKey: key,
    queryFn: ({ signal }) => directoryApi.user('alice', signal),
  })
  const refused = assert.rejects(pending)
  await started
  await purgeSessionQueries(client, {
    state: 'authenticated',
    context_id: 'new-context',
  } as Parameters<typeof purgeSessionQueries>[1])
  await refused
  assert.equal(aborted, true)
  for (const removed of [key, groups, items, access])
    assert.equal(client.getQueryCache().find({ queryKey: removed, exact: true }), undefined)
  assert.deepEqual(client.getQueryData(keep), { users: [] })
})
