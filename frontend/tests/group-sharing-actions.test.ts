import assert from 'node:assert/strict'
import { test } from 'node:test'
import {
  groupSharingApi,
  sharingApplyView,
  sharingRequestView,
  validIdentifier,
  validUsername,
} from '../src/api/group-sharing.ts'

const ID = 'a'.repeat(32)
const GROUP = 'b'.repeat(32)
const CSRF = 'test-csrf-token'
const view = {
  id: ID,
  preview_id: GROUP,
  operation: 'share',
  state: 'preview',
  item_id: ID,
  item_title: 'Flood map',
  item_type: 'Web Map',
  group_id: GROUP,
  group_title: 'Operations',
  group_owner: 'alice',
  group_access: 'org',
  username: 'alice',
  membership: 'reported_member',
  memberships_truncated: false,
  is_admin: false,
  admin_note: null,
  before_groups: [],
  requested_groups: [GROUP],
  dependencies: [],
  dependency_edges: 0,
  dependencies_truncated: false,
  created_at: '2026-11-14T07:47:00Z',
  expires_at: '2026-11-14T07:49:00Z',
  claimed_at: null,
  intent_at: null,
  completed_at: null,
  native_receipt: null,
  confirmation_consumed: false,
  apply_available: true,
  consent_restored: false,
  sharing_state_verified: false,
  effective_access_tested: false,
  limitations: ['Saved preview only.'],
}
const applyOutcome = {
  request: { ...view, state: 'receipt_observed', native_receipt: 'accepted' },
  native_receipt: 'accepted',
  recheck: 'verified',
  recheck_checked_at: '2026-11-14T07:48:00Z',
  limitations: ['A native receipt is Portal’s reply to one request.'],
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

test('sharing request view keeps a valid saved preview and drops unknown fields', () => {
  assert.deepEqual(sharingRequestView({ ...view, raw: 'private' }, ID), view)
  assert.throws(() => sharingRequestView({ ...view, item_id: ID.toUpperCase() }, ID))
  assert.equal(validIdentifier(ID.toUpperCase()), true)
  assert.equal(validIdentifier('../private'), false)
  assert.equal(validUsername('alice'), true)
  assert.equal(validUsername('DOMAIN\\alice'), true)
  assert.equal(validUsername(''), false)
  assert.equal(validUsername('a/b'), false)
  assert.equal(validUsername('.'), false)
  assert.equal(validUsername('x'.repeat(129)), false)
})

test('sharing request view accepts an additive share: existing groups kept, new group added', () => {
  const additive = sharingRequestView(
    {
      ...view,
      before_groups: ['c'.repeat(32)],
      requested_groups: ['c'.repeat(32), GROUP],
    },
    ID,
  )
  assert.deepEqual(additive.before_groups, ['c'.repeat(32)])
  assert.deepEqual(additive.requested_groups, ['c'.repeat(32), GROUP])
  const unshare = sharingRequestView(
    {
      ...view,
      operation: 'unshare',
      before_groups: ['c'.repeat(32), GROUP],
      requested_groups: ['c'.repeat(32)],
    },
    ID,
  )
  assert.deepEqual(unshare.before_groups, ['c'.repeat(32), GROUP])
  assert.deepEqual(unshare.requested_groups, ['c'.repeat(32)])
})

test('sharing request view defaults a missing before_groups to no groups', () => {
  const { before_groups: _before, ...withoutBefore } = view
  void _before
  assert.deepEqual(sharingRequestView(withoutBefore, ID).before_groups, [])
  assert.deepEqual(sharingRequestView({ ...view, before_groups: null }, ID).before_groups, [])
  assert.deepEqual(
    sharingApplyView({ ...applyOutcome, request: withoutBefore }).request.before_groups,
    [],
  )
})

test('sharing request view keeps the backend admin context when reported', () => {
  const admin = sharingRequestView(
    {
      ...view,
      is_admin: true,
      admin_note: 'Sharing as Portal Administrator on behalf of portal.admin.',
    },
    ID,
  )
  assert.equal(admin.is_admin, true)
  assert.equal(admin.admin_note, 'Sharing as Portal Administrator on behalf of portal.admin.')
  assert.equal(sharingRequestView(view, ID).is_admin, false)
  assert.equal(sharingRequestView(view, ID).admin_note, null)
  for (const value of [
    { ...view, is_admin: 'yes' },
    { ...view, admin_note: '' },
    { ...view, admin_note: 42 },
  ])
    assert.throws(() => sharingRequestView(value, ID), /could not be verified/)
})

test('preview surfaces an already-shared refusal with the backend detail verbatim', async (t) => {
  browserWindow(t)
  t.mock.method(globalThis, 'fetch', async () =>
    Response.json(
      { detail: 'This item is already shared with the selected group.' },
      { status: 409 },
    ),
  )
  await assert.rejects(groupSharingApi.preview(ID, GROUP, 'alice', CSRF), (failure: unknown) => {
    assert.equal((failure as Error).message, 'This item is already shared with the selected group.')
    return true
  })
})

test('preview surfaces the owner-not-member refusal with the backend detail verbatim', async (t) => {
  browserWindow(t)
  t.mock.method(globalThis, 'fetch', async () =>
    Response.json(
      {
        detail:
          'The item owner portal.admin is not a member of the selected group. Add the owner to the group first.',
      },
      { status: 409 },
    ),
  )
  await assert.rejects(groupSharingApi.preview(ID, GROUP, 'alice', CSRF), (failure: unknown) => {
    assert.equal(
      (failure as Error).message,
      'The item owner portal.admin is not a member of the selected group. Add the owner to the group first.',
    )
    return true
  })
})

test('preview sends the signed-in admin username unchanged: no client ownership check', async (t) => {
  browserWindow(t)
  let sentBody = ''
  t.mock.method(globalThis, 'fetch', async (path: string, options: RequestInit) => {
    sentBody = String(options.body)
    // The item is owned by another user (portal.admin); the signed-in admin
    // portaladmin is the subject. The client never checks owner == subject —
    // the backend decides whether the admin may share it.
    return Response.json({ ...view, username: 'portaladmin' })
  })
  const result = await groupSharingApi.preview(ID, GROUP, 'portaladmin', CSRF)
  assert.equal(result.username, 'portaladmin')
  assert.equal(
    sentBody,
    JSON.stringify({ item_id: ID, group_id: GROUP, username: 'portaladmin', operation: 'share' }),
  )
})

test('sharing request view refuses unverified or out-of-bounds records', () => {
  for (const value of [
    null,
    [],
    { ...view, item_id: GROUP },
    { ...view, operation: 'delete' },
    { ...view, state: 'done' },
    { ...view, item_type: 'Dashboard' },
    { ...view, group_id: '../private' },
    { ...view, group_access: 'everyone' },
    { ...view, membership: 'member' },
    { ...view, before_groups: [GROUP, GROUP] },
    { ...view, requested_groups: ['not-an-id'] },
    {
      ...view,
      dependencies: [{ key: GROUP, kind: 'url', state: 'observed', depth: 1, sharing: null }],
    },
    {
      ...view,
      dependencies: [
        { key: 'c'.repeat(64), kind: 'item', state: 'observed', depth: 1, sharing: null },
      ],
    },
    {
      ...view,
      dependencies: Array(25).fill({
        key: GROUP,
        kind: 'item',
        state: 'observed',
        depth: 1,
        sharing: null,
      }),
    },
    { ...view, dependency_edges: 81 },
    { ...view, dependency_edges: 1.5 },
    { ...view, native_receipt: 'maybe' },
    { ...view, apply_available: 'yes' },
    { ...view, consent_restored: true },
    { ...view, sharing_state_verified: true },
    { ...view, effective_access_tested: true },
    { ...view, limitations: [] },
    { ...view, created_at: '2026-02-30T07:47:00Z' },
    { ...view, expires_at: '2026-11-14T07:49:00+03:00' },
  ])
    assert.throws(() => sharingRequestView(value, ID), /could not be verified/)
})

test('sharing apply view keeps receipt and recheck as separate facts', () => {
  assert.deepEqual(sharingApplyView(applyOutcome), {
    ...applyOutcome,
    request: { ...applyOutcome.request },
  })
  for (const value of [
    { ...applyOutcome, native_receipt: 'maybe' },
    { ...applyOutcome, recheck: 'passed' },
    { ...applyOutcome, recheck_checked_at: 'not-a-date' },
    { ...applyOutcome, limitations: [] },
    { ...applyOutcome, request: { ...view, state: 'done' } },
  ])
    assert.throws(() => sharingApplyView(value), /could not be verified/)
})

test('preview sends one fixed POST with exact ids and the CSRF token', async (t) => {
  browserWindow(t)
  let calls = 0
  t.mock.method(globalThis, 'fetch', async (path: string, options: RequestInit) => {
    calls++
    assert.equal(path, '/api/group-sharing/previews')
    assert.equal(options.method, 'POST')
    assert.equal(options.credentials, 'same-origin')
    assert.equal(new Headers(options.headers).get('Content-Type'), 'application/json')
    assert.equal(new Headers(options.headers).get('X-CSRF-Token'), CSRF)
    assert.equal(
      options.body,
      JSON.stringify({ item_id: ID, group_id: GROUP, username: 'alice', operation: 'share' }),
    )
    return Response.json(view)
  })
  assert.deepEqual(
    await groupSharingApi.preview(ID.toUpperCase(), GROUP.toUpperCase(), ' alice ', CSRF),
    view,
  )
  assert.equal(calls, 1)
  await assert.rejects(
    groupSharingApi.preview(ID, '../private', 'alice', CSRF),
    /could not be verified/,
  )
  await assert.rejects(groupSharingApi.preview(ID, GROUP, 'a/b', CSRF), /could not be verified/)
  await assert.rejects(groupSharingApi.preview(ID, GROUP, 'alice', ''), /could not be verified/)
  assert.equal(calls, 1)
})

test('preview sends the selected unshare operation', async (t) => {
  browserWindow(t)
  let calls = 0
  t.mock.method(globalThis, 'fetch', async (path: string, options: RequestInit) => {
    calls++
    assert.equal(path, '/api/group-sharing/previews')
    assert.equal(
      options.body,
      JSON.stringify({ item_id: ID, group_id: GROUP, username: 'alice', operation: 'unshare' }),
    )
    return Response.json({
      ...view,
      operation: 'unshare',
      before_groups: [GROUP],
      requested_groups: [],
    })
  })
  const result = await groupSharingApi.preview(ID, GROUP, 'alice', CSRF, 'unshare')
  assert.equal(result.operation, 'unshare')
  assert.deepEqual(result.before_groups, [GROUP])
  assert.equal(calls, 1)
})

test('apply sends literal confirmation once and recovery sends no body', async (t) => {
  browserWindow(t)
  const seen: { path: string; options: RequestInit }[] = []
  t.mock.method(globalThis, 'fetch', async (path: string, options: RequestInit) => {
    seen.push({ path, options })
    if (path.endsWith('/apply')) return Response.json(applyOutcome)
    return Response.json({
      ...view,
      operation: 'unshare',
      before_groups: [GROUP],
      requested_groups: [],
    })
  })
  assert.deepEqual(await groupSharingApi.apply(ID, CSRF), {
    ...applyOutcome,
    request: { ...applyOutcome.request },
  })
  assert.equal(seen[0].path, `/api/group-sharing/requests/${ID}/apply`)
  assert.equal(seen[0].options.body, JSON.stringify({ confirmed: true }))
  assert.equal(new Headers(seen[0].options.headers).get('X-CSRF-Token'), CSRF)
  const recovery = await groupSharingApi.recovery(ID, CSRF)
  assert.equal(recovery.operation, 'unshare')
  assert.equal(seen[1].path, `/api/group-sharing/requests/${ID}/recovery`)
  assert.equal(seen[1].options.body, undefined)
  assert.equal(new Headers(seen[1].options.headers).get('Content-Type'), null)
  await assert.rejects(groupSharingApi.apply('../private', CSRF), /could not be verified/)
  assert.equal(seen.length, 2)
})

test('status sends one fixed GET and a 401 expires the session', async (t) => {
  browserWindow(t)
  const controller = new AbortController()
  let calls = 0
  let expired = 0
  let sent: AbortSignal | null = null
  window.addEventListener('console-session-expired', () => expired++)
  t.mock.method(globalThis, 'fetch', async (path: string, options: RequestInit) => {
    calls++
    sent = options.signal ?? null
    assert.equal(path, `/api/group-sharing/requests/${ID}`)
    assert.equal(new Headers(options.headers).get('X-Console-Request'), '1')
    return Response.json(view)
  })
  assert.deepEqual(await groupSharingApi.status(ID, controller.signal), view)
  t.mock.method(globalThis, 'fetch', async () =>
    Response.json({ detail: 'Sign in again.' }, { status: 401 }),
  )
  await assert.rejects(groupSharingApi.status(ID, controller.signal), /Sign in again/)
  assert.equal(expired, 1)
  assert.equal(calls, 1)
  // The fetch signal is the caller signal combined with a 15 s timeout, so
  // it is a distinct object that must still abort when the caller aborts.
  controller.abort()
  assert.equal(sent?.aborted, true)
})

test('picker labels show name, owner, access, membership and member count', async () => {
  const { groupOptionLabel, userOptionLabel } =
    await import('../src/features/easy/sharing-pickers.ts')
  assert.equal(
    groupOptionLabel({
      id: GROUP,
      title: 'Sample Group',
      owner: 'alice',
      access: 'private',
      snippet: null,
      org_id: null,
      created_ms: null,
      modified_ms: null,
      is_invitation_only: true,
      is_view_only: false,
      member_count: 1,
      member_type: 'owner',
    }),
    'Sample Group — alice · private · owner · 1 member',
  )
  assert.equal(
    groupOptionLabel({
      id: GROUP,
      title: 'Water Team',
      owner: 'bob',
      access: 'org',
      snippet: null,
      org_id: null,
      created_ms: null,
      modified_ms: null,
      is_invitation_only: null,
      is_view_only: null,
      member_count: null,
      member_type: null,
    }),
    'Water Team — bob · org',
  )
  assert.equal(
    userOptionLabel({
      username: 'alice',
      full_name: 'Alice A',
      role: null,
      role_id: null,
      access: 'org',
      provider: null,
      disabled: false,
      last_login_ms: null,
      created_ms: null,
      org_id: null,
    }),
    'Alice A (alice)',
  )
  assert.equal(
    userOptionLabel({
      username: 'bob',
      full_name: null,
      role: null,
      role_id: null,
      access: 'org',
      provider: null,
      disabled: false,
      last_login_ms: null,
      created_ms: null,
      org_id: null,
    }),
    'bob',
  )
})
