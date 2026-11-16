import assert from 'node:assert/strict'
import { test } from 'node:test'
import { userAccessTraceView, userTraceApi } from '../src/api/user-trace.ts'

const ITEM = 'a'.repeat(32)
const DEP = 'b'.repeat(32)
const GROUP = '1'.repeat(32)

const step = {
  node_key: ITEM,
  item_id: ITEM,
  title: 'Sample Web Map',
  depth: 0,
  path: ['Sample Web Map'],
  kind: 'item',
  access: 'allows',
  how: 'group',
  how_detail: 'Shared with the Sample Group group',
  sentence:
    'bob can open Sample Web Map: it is shared with the Sample Group group, and bob is a member.',
  next_step: 'No sharing change is needed for Sample Web Map.',
  matched_groups: [{ id: GROUP, title: 'Sample Group' }],
  observed_sharing: 'shared',
  item_type: 'Web Map',
  is_cut: false,
}
const cutStep = {
  node_key: DEP,
  item_id: DEP,
  title: 'Parcel layer',
  depth: 1,
  path: ['Sample Web Map', 'Parcel layer'],
  kind: 'item',
  access: 'none',
  how: 'none',
  how_detail: 'No sharing route was found',
  sentence:
    'bob cannot reach Parcel layer through sharing: no sharing route was found for bob. This is where the flow cuts.',
  next_step: 'Add bob to one of the groups Parcel layer is shared with.',
  matched_groups: [],
  observed_sharing: 'shared',
  item_type: 'Feature Service',
  is_cut: true,
}
const blocked = {
  item_id: ITEM,
  username: 'bob',
  verdict: 'blocked',
  cut_node_key: DEP,
  cut_title: 'Parcel layer',
  steps: [step, cutStep],
  subject: {
    username: 'bob',
    status: 'observed',
    disabled: false,
    org_id: 'org1',
    group_count: 1,
    groups_truncated: false,
    checked_at: '2026-11-16T10:00:00Z',
    notes: [],
  },
  limitations: ['A sharing-prerequisite inspection, not a live test of effective user access.'],
  effective_access_tested: false,
  checked_at: '2026-11-16T10:00:00Z',
  scope: 'Signed-in Portal user alice',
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

test('user trace view keeps a valid blocked trace and drops unknown fields', () => {
  assert.deepEqual(userAccessTraceView({ ...blocked, raw: 'private' }), blocked)
})

test('user trace view refuses mismatched cuts and bad enums', () => {
  for (const value of [
    null,
    [],
    { ...blocked, verdict: 'maybe' },
    { ...blocked, steps: [] },
    { ...blocked, cut_node_key: ITEM },
    { ...blocked, cut_title: 'Sample Web Map' },
    { ...blocked, steps: [{ ...cutStep, is_cut: false }] },
    { ...blocked, steps: [step, { ...cutStep, access: 'allows' }] },
    { ...blocked, steps: [step, { ...cutStep, how: 'group' }] },
    { ...blocked, steps: [step, { ...cutStep, depth: 0 }] },
    { ...blocked, steps: [step, { ...cutStep, item_id: 'not-an-id' }] },
    { ...blocked, steps: [step, { ...cutStep, matched_groups: [{ id: GROUP }] }] },
    { ...blocked, effective_access_tested: true },
    { ...blocked, checked_at: '2026-11-16 10:00:00' },
    { ...blocked, subject: { ...blocked.subject, status: 'maybe' } },
    { ...blocked, limitations: 'not-a-list' },
  ])
    assert.throws(() => userAccessTraceView(value), /could not be verified/)
})

test('user trace view accepts a can-reach trace with no cut', () => {
  const clear = {
    ...blocked,
    verdict: 'can_reach',
    cut_node_key: null,
    cut_title: null,
    steps: [step],
  }
  assert.deepEqual(userAccessTraceView(clear), clear)
})

test('user trace read calls the trace endpoint with the encoded username', async (t) => {
  browserWindow(t)
  const calls: { path: unknown; options: unknown }[] = []
  t.mock.method(globalThis, 'fetch', async (path, options) => {
    calls.push({ path, options })
    return Response.json(blocked)
  })
  const signal = new AbortController().signal
  const trace = await userTraceApi.read(ITEM, 'bob smith', signal)
  assert.equal(trace.verdict, 'blocked')
  assert.equal(trace.cut_title, 'Parcel layer')
  assert.equal(calls.length, 1)
  assert.equal(calls[0].path, `/api/access/${ITEM}/user-trace?username=bob%20smith`)
  const options = calls[0].options as { headers: Record<string, string>; signal: AbortSignal }
  assert.equal(options.headers['X-Console-Request'], '1')
  assert.equal(options.signal.aborted, false)
})
