import assert from 'node:assert/strict'
import { describe, it } from 'node:test'
import type { GroupsPage, PortalGroup } from '../src/api/directory-types.ts'
import { fetchAllGroups, mergeGroupLists } from '../src/features/easy/group-search.ts'

function group(overrides: Partial<PortalGroup> = {}): PortalGroup {
  return {
    id: '1'.repeat(32),
    title: 'Future Team',
    owner: 'alice',
    access: 'org',
    snippet: null,
    org_id: null,
    created_ms: null,
    modified_ms: null,
    is_invitation_only: false,
    is_view_only: false,
    member_count: null,
    member_type: 'member',
    ...overrides,
  }
}

function page(groups: PortalGroup[], total: number, nextStart: number): GroupsPage {
  return {
    groups,
    total,
    next_start: nextStart,
    start: 1,
    scope: 'test',
    checked_at: new Date(),
  }
}

describe('mergeGroupLists', () => {
  it('keeps mine first and appends global-only groups without duplicates', () => {
    const mine = [group({ id: '1'.repeat(32), title: 'Mine One' })]
    const extra = [
      group({ id: '1'.repeat(32), title: 'Mine One' }),
      group({ id: '2'.repeat(32), title: 'Future of Egypt', member_type: null }),
    ]
    assert.deepEqual(
      mergeGroupLists(mine, extra).map((entry) => entry.title),
      ['Mine One', 'Future of Egypt'],
    )
  })
})

describe('fetchAllGroups', () => {
  it('follows next_start until Portal says -1 instead of showing only page one', async () => {
    const first = page([group({ id: '1'.repeat(32) })], 3, 2)
    const second = page([group({ id: '2'.repeat(32) })], 3, -1)
    const calls: string[] = []
    const fetched = await fetchAllGroups(
      new URLSearchParams({ mine: 'true' }),
      new AbortController().signal,
      async (params) => {
        calls.push(params.get('start') ?? '')
        return params.get('start') === '2' ? second : first
      },
    )
    assert.deepEqual(calls, ['1', '2'])
    assert.equal(fetched.length, 2)
  })

  it('stops when the next page does not advance', async () => {
    const fetched = await fetchAllGroups(
      new URLSearchParams(),
      new AbortController().signal,
      async () => page([group()], 1, 1),
    )
    assert.equal(fetched.length, 1)
  })

  it('loads every page through the directory API by default, as the item-page panel does', async (t) => {
    // The item-page panel calls fetchAllGroups with no custom fetcher, so
    // the default (directoryApi.groups) must itself page — otherwise the
    // panel would still show only the first 20 groups.
    const previous = Object.getOwnPropertyDescriptor(globalThis, 'window')
    Object.defineProperty(globalThis, 'window', { configurable: true, value: new EventTarget() })
    t.after(() =>
      previous
        ? Object.defineProperty(globalThis, 'window', previous)
        : Reflect.deleteProperty(globalThis, 'window'),
    )
    const requested: string[] = []
    t.mock.method(globalThis, 'fetch', async (path: string) => {
      requested.push(path)
      const start = new URL(path, 'http://console.invalid').searchParams.get('start')
      const groups =
        start === '2' ? [group({ id: '2'.repeat(32) })] : [group({ id: '1'.repeat(32) })]
      return Response.json(page(groups, 2, start === '2' ? -1 : 2))
    })
    const fetched = await fetchAllGroups(
      new URLSearchParams({ mine: 'true' }),
      new AbortController().signal,
    )
    assert.deepEqual(
      fetched.map((entry) => entry.id),
      ['1'.repeat(32), '2'.repeat(32)],
    )
    assert.ok(requested.every((path) => path.includes('mine=true')))
    assert.ok(requested.some((path) => path.includes('start=2')))
  })
})
