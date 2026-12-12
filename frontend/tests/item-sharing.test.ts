import assert from 'node:assert/strict'
import { test } from 'node:test'
import { QueryClient } from '@tanstack/react-query'
import type { AuthStatus } from '../src/api/auth-types.ts'
import { itemSharingApi, itemSharingReport } from '../src/api/item-sharing.ts'
import { purgeSessionQueries } from '../src/features/auth/session-cache.ts'

const ID = 'a'.repeat(32)
const GROUP = 'b'.repeat(32)
const report = {
  item_id: ID,
  sharing: 'shared',
  groups: [{ id: GROUP, title: 'Operations' }],
  group_evidence: 'observed',
  groups_truncated: false,
  sharing_complete: false,
  effective_access_tested: false,
  scope: 'Visible to signed-in user',
  checked_at: '2026-10-22T05:30:00.123456+00:00',
  limitations: ['Visible groups only.'],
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

test('sharing projection keeps minimal group links and honest incomplete evidence', () => {
  assert.deepEqual(
    itemSharingReport(
      { ...report, raw: 'private', groups: [{ ...report.groups[0], members: ['private'] }] },
      ID,
    ),
    { ...report, title: null },
  )
  assert.deepEqual(
    itemSharingReport({ ...report, groups: [], group_evidence: 'unavailable' }, ID).groups,
    [],
  )
  assert.equal(itemSharingReport({ ...report, groups: [] }, ID).group_evidence, 'observed')
  const capped = itemSharingReport(
    {
      ...report,
      groups: Array.from({ length: 100 }, (_, i) => ({
        id: i.toString(16).padStart(32, '0'),
        title: `Group ${i}`,
      })),
      groups_truncated: true,
    },
    ID,
  )
  assert.equal(capped.groups.length, 100)
  assert.equal(capped.groups_truncated, true)
  for (const value of [
    null,
    [],
    { ...report, item_id: GROUP },
    { ...report, sharing: ['shared'] },
    { ...report, sharing_complete: true },
    { ...report, effective_access_tested: true },
    { ...report, group_evidence: 'complete' },
    { ...report, group_evidence: 'unavailable' },
    { ...report, groups_truncated: true },
    { ...report, groups: [report.groups[0], report.groups[0]] },
    { ...report, groups: [{ id: '../private', title: 'Bad' }] },
    { ...report, groups: [{ id: GROUP, title: ' ' }] },
    { ...report, groups: Array(101).fill(report.groups[0]) },
    { ...report, limitations: [] },
    { ...report, scope: '' },
  ])
    assert.throws(() => itemSharingReport(value, ID), /could not be verified/)
})

test('group titles follow the backend Unicode scalar length and Python blank rule', () => {
  const titled = (title: string) => ({ ...report, groups: [{ id: GROUP, title }] })
  const lone = (unit: number) => String.fromCharCode(unit)
  // 1024 astral code points are 2048 UTF-16 units; the backend counts code points.
  for (const title of ['\u{1f310}'.repeat(1024), '\u{feff}', '\u{200b}'])
    assert.equal(itemSharingReport(titled(title), ID).groups[0].title, title)
  for (const title of [
    '\u{1f310}'.repeat(1025),
    '',
    '\x1c',
    '\x85',
    '\t\n\v\f\r\x1c\x1d\x1e\x1f \x85\xa0\u{1680}\u{2000}\u{200a}\u{2028}\u{2029}\u{202f}\u{205f}\u{3000}',
    // Lone surrogates are not Unicode scalar values: high, low, embedded, reversed and trailing.
    lone(0xd800),
    lone(0xdfff),
    `A${lone(0xdc00)}B`,
    lone(0xdf10) + lone(0xd83c),
    '\u{1f310}'.repeat(1023) + lone(0xd83c),
  ])
    assert.throws(() => itemSharingReport(titled(title), ID), /could not be verified/)
})

test('sharing report refuses invalid or ambiguous observation timestamps', () => {
  for (const checked_at of [
    '2026-02-30T05:30:00Z',
    '2026-10-22T25:30:00Z',
    '2026-10-22T05:30:00',
    '2026-10-22T05:30:00+03:00',
    '0000-01-01T00:00:00Z',
    'PRIVATE',
  ])
    assert.throws(() => itemSharingReport({ ...report, checked_at }, ID), /could not be verified/)
  assert.equal(
    itemSharingReport({ ...report, checked_at: '2024-02-29T00:00:00Z' }, ID).checked_at,
    '2024-02-29T00:00:00Z',
  )
})

test('actual sharing read normalizes only a valid ID, sends one fixed GET and propagates refusal', async (t) => {
  browserWindow(t)
  const controller = new AbortController()
  let calls = 0
  let sent: AbortSignal | null = null
  t.mock.method(globalThis, 'fetch', async (path: string, options: RequestInit) => {
    calls++
    sent = options.signal ?? null
    assert.equal(path, `/api/content/${ID}/sharing`)
    assert.equal(options.body, undefined)
    assert.equal(new Headers(options.headers).get('X-Console-Request'), '1')
    return Response.json(report)
  })
  assert.deepEqual(await itemSharingApi.read(ID.toUpperCase(), controller.signal), {
    ...report,
    title: null,
  })
  await assert.rejects(
    itemSharingApi.read('../private', controller.signal),
    /could not be verified/,
  )
  assert.equal(calls, 1)
  let expired = 0
  window.addEventListener('console-session-expired', () => expired++)
  t.mock.method(globalThis, 'fetch', async () =>
    Response.json({ detail: 'Sign in again.' }, { status: 401 }),
  )
  await assert.rejects(itemSharingApi.read(ID, controller.signal), /Sign in again/)
  assert.equal(expired, 1)
  // The fetch signal is the caller signal combined with a 15 s timeout, so
  // it is a distinct object that must still abort when the caller aborts.
  controller.abort()
  assert.equal(sent?.aborted, true)
})

test('anonymous verification with unchanged context cancels a real sharing read and withholds late response', async (t) => {
  browserWindow(t)
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  t.after(() => client.clear())
  let signal!: AbortSignal
  let release!: (response: Response) => void
  let expired = 0
  window.addEventListener('console-session-expired', () => expired++)
  t.mock.method(globalThis, 'fetch', async (_path: string, options: RequestInit) => {
    signal = options.signal as AbortSignal
    return new Promise<Response>((resolve) => {
      release = resolve
    })
  })
  const key = ['item-sharing', 'same-context', ID]
  client.setQueryData(['item-sharing', 'same-context', GROUP], report)
  client.setQueryData(['item', 'same-context', ID], 'public-capable metadata')
  const pending = client
    .fetchQuery({ queryKey: key, queryFn: ({ signal }) => itemSharingApi.read(ID, signal) })
    .catch(() => undefined)
  const anonymous: AuthStatus = {
    state: 'anonymous',
    context_id: 'same-context',
    csrf_token: 'synthetic',
    portal_url: 'https://fixture.test/portal',
    identity: null,
    expires_at: null,
    idle_timeout_minutes: 15,
  }
  await purgeSessionQueries(client, anonymous)
  assert.equal(signal.aborted, true)
  release(Response.json({ detail: 'Late old-session refusal' }, { status: 401 }))
  await pending
  await new Promise<void>((resolve) => setImmediate(resolve))
  assert.equal(expired, 0)
  assert.equal(client.getQueryData(key), undefined)
  assert.equal(client.getQueryData(['item-sharing', 'same-context', GROUP]), undefined)
  assert.equal(client.getQueryData(['item', 'same-context', ID]), 'public-capable metadata')
})

test('item title passes through the report contract', () => {
  assert.equal(itemSharingReport({ ...report, title: 'Water' }, ID).title, 'Water')
  assert.equal(itemSharingReport(report, ID).title, null)
  assert.throws(() => itemSharingReport({ ...report, title: '' }, ID), /could not be verified/)
})
