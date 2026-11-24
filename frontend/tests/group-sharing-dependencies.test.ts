import assert from 'node:assert/strict'
import { test } from 'node:test'
import {
  dependencySharingApi,
  dependencySharingPlan,
} from '../src/api/group-sharing-dependencies.ts'

const ID = 'a'.repeat(32)
const GROUP = 'b'.repeat(32)
const DEP = 'c'.repeat(32)
const OTHER = 'd'.repeat(32)
const root = {
  key: ID,
  item_id: ID,
  title: 'Root map',
  item_type: 'Web Map',
  kind: 'item',
  depth: 0,
  group_sharing: 'not_shared',
  plan: 'share',
  plan_reason: null,
  note: 'Private and not shared with the selected group yet.',
}
const shareable = {
  key: DEP,
  item_id: DEP,
  title: 'Owned map',
  item_type: 'Web Map',
  kind: 'item',
  depth: 1,
  group_sharing: 'not_shared',
  plan: 'share',
  plan_reason: null,
  note: 'Private and not shared with the selected group yet.',
}
const layer = {
  key: OTHER,
  item_id: OTHER,
  title: 'Owned layer',
  item_type: 'Feature Service',
  kind: 'item',
  depth: 1,
  group_sharing: 'not_shared',
  plan: 'blocked',
  plan_reason: 'unsupported_type',
  note: 'Governed sharing supports Web Map and Web Mapping Application items only. A Feature Service must be shared in Portal itself.',
}
const plan = {
  item_id: ID,
  group_id: GROUP,
  username: 'alice',
  root,
  dependencies: [shareable, layer],
  dependencies_truncated: false,
  checked_at: '2026-11-14T07:47:00Z',
  scope: 'synthetic',
  sharing_applied: false,
  effective_access_tested: false,
  limitations: ['Read-only plan only.'],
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

test('dependency sharing plan keeps a valid plan and drops unknown fields', () => {
  const kept = dependencySharingPlan({ ...plan, raw: 'private' }, ID, GROUP)
  assert.equal(kept.root.plan, 'share')
  assert.equal(kept.dependencies[1].plan_reason, 'unsupported_type')
  assert.equal(kept.sharing_applied, false)
  assert.equal(kept.effective_access_tested, false)
})

test('dependency sharing plan refuses unverified or out-of-bounds plans', () => {
  const badRoot = { ...root, plan: 'share', plan_reason: 'fenced' }
  const badBlocked = { ...layer, plan: 'blocked', plan_reason: null }
  const badNone = { ...layer, plan: 'none', plan_reason: 'fenced' }
  // `shared_with_other_groups` is no longer a live reason: the backend never
  // emits it — a row shared with other groups but not the target is marked
  // `share` with no reason. A row carrying it, blocked or no-change, cannot
  // be verified under additive sharing, so the whole plan is refused.
  const badBlockedOther = {
    ...shareable,
    plan: 'blocked',
    plan_reason: 'shared_with_other_groups',
    note: 'Shared with other groups, but not this one.',
  }
  const badNoneOther = {
    ...shareable,
    plan: 'none',
    plan_reason: 'shared_with_other_groups',
    note: 'Shared with other groups, but not this one.',
  }
  const badKey = { ...shareable, key: 'not-an-id' }
  const badUrl = { ...shareable, kind: 'url', item_id: DEP }
  const badDepth = { ...shareable, depth: 4 }
  for (const value of [
    null,
    [],
    { ...plan, dependencies: Array.from({ length: 25 }, () => shareable) },
    { ...plan, root: badRoot },
    { ...plan, dependencies: [badBlocked] },
    { ...plan, dependencies: [badNone] },
    { ...plan, dependencies: [badBlockedOther] },
    { ...plan, dependencies: [badNoneOther] },
    { ...plan, dependencies: [badKey] },
    { ...plan, dependencies: [badUrl] },
    { ...plan, dependencies: [badDepth] },
    { ...plan, sharing_applied: true },
    { ...plan, limitations: [] },
  ]) {
    assert.throws(() => dependencySharingPlan(value, ID, GROUP))
  }
  assert.throws(() => dependencySharingPlan(plan, OTHER, GROUP))
  assert.throws(() => dependencySharingPlan(plan, ID, OTHER))
  // A URL row carries an opaque digest key and no item id.
  const urlRow = {
    key: 'url:0123456789abcdef0123',
    item_id: null,
    title: null,
    item_type: null,
    kind: 'url',
    depth: 1,
    group_sharing: 'unknown',
    plan: 'blocked',
    plan_reason: 'external_reference',
    note: 'This is a service or external address, not a Portal item.',
  }
  assert.equal(
    dependencySharingPlan({ ...plan, dependencies: [urlRow] }, ID, GROUP).dependencies[0].kind,
    'url',
  )
})

test('dependency sharing plan accepts a row shared with other groups but not the target', () => {
  // The backend shape for that row under additive sharing: marked `share`
  // with no reason, not `none` or `blocked` with `shared_with_other_groups`.
  const elsewhere = {
    key: OTHER,
    item_id: OTHER,
    title: 'Shared elsewhere',
    item_type: 'Web Map',
    kind: 'item',
    depth: 1,
    group_sharing: 'not_shared',
    plan: 'share',
    plan_reason: null,
    note: 'Not shared with the selected group yet; sharing adds this group and keeps any others.',
  }
  const kept = dependencySharingPlan({ ...plan, dependencies: [elsewhere] }, ID, GROUP)
  assert.equal(kept.dependencies[0].plan, 'share')
  assert.equal(kept.dependencies[0].plan_reason, null)
  assert.equal(kept.dependencies[0].group_sharing, 'not_shared')
})

test('dependency sharing plan reads the exact endpoint and honours abort', async (t) => {
  browserWindow(t)
  const calls: { path: string; options: RequestInit }[] = []
  t.mock.method(globalThis, 'fetch', async (path: string, options: RequestInit) => {
    calls.push({ path, options })
    return Response.json(plan)
  })
  const controller = new AbortController()
  const result = await dependencySharingApi.plan(ID, GROUP, 'alice', controller.signal)
  controller.abort()
  assert.equal(result.root.item_id, ID)
  assert.equal(calls.length, 1)
  assert.equal(
    calls[0].path,
    `/api/group-sharing/dependencies?item_id=${ID}&group_id=${GROUP}&username=alice`,
  )
  assert.equal(calls[0].options.signal?.aborted, true)
  assert.equal(calls[0].options.body, undefined)
})

test('dependency sharing plan refuses invalid ids and usernames without a request', async (t) => {
  browserWindow(t)
  let calls = 0
  t.mock.method(globalThis, 'fetch', async () => {
    calls += 1
    return Response.json(plan)
  })
  const signal = new AbortController().signal
  for (const args of [
    ['../private', GROUP, 'alice'],
    [ID, GROUP, ''],
    [ID, GROUP, 'a/b'],
  ] as const) {
    await assert.rejects(() => dependencySharingApi.plan(args[0], args[1], args[2], signal))
  }
  assert.equal(calls, 0)
})
