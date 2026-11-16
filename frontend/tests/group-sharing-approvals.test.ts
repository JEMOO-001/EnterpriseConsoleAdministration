import assert from 'node:assert/strict'
import { test } from 'node:test'
import { groupSharingApi, sharingApproval, sharingApprovalsPage } from '../src/api/group-sharing.ts'

const ID = 'a'.repeat(32)
const GROUP = 'b'.repeat(32)
const CSRF = 'test-csrf-token'
const approval = {
  id: ID,
  item_id: ID,
  group_id: GROUP,
  operation: 'share',
  username: 'alice',
  item_title: 'Private map',
  group_title: 'Planning',
  preview_id: null,
  request_id: null,
  created_at: '2026-11-16T10:00:00Z',
  revoked_at: null,
  revoked: false,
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

test('sharing approval keeps a valid record and drops unknown fields', () => {
  assert.deepEqual(sharingApproval({ ...approval, raw: 'private' }), approval)
  assert.deepEqual(sharingApproval({ ...approval, item_title: null, group_title: null }), {
    ...approval,
    item_title: null,
    group_title: null,
  })
  for (const value of [
    null,
    [],
    { ...approval, id: '../private' },
    { ...approval, operation: 'delete' },
    { ...approval, username: '' },
    { ...approval, preview_id: 'not-an-id' },
    { ...approval, created_at: '2026-11-16T10:00:00+03:00' },
    { ...approval, revoked_at: 'not-a-date' },
    { ...approval, revoked: 'no' },
  ])
    assert.throws(() => sharingApproval(value), /could not be verified/)
})

test('sharing approvals page keeps the list and refuses more than 100 rows', () => {
  assert.deepEqual(sharingApprovalsPage({ approvals: [approval], limited: false }), {
    approvals: [approval],
    limited: false,
  })
  assert.throws(
    () => sharingApprovalsPage({ approvals: Array(101).fill(approval), limited: true }),
    /could not be verified/,
  )
  assert.throws(
    () => sharingApprovalsPage({ approvals: [approval], limited: 'yes' }),
    /could not be verified/,
  )
})

test('record approval sends one exact POST with the operation and titles', async (t) => {
  browserWindow(t)
  let calls = 0
  t.mock.method(globalThis, 'fetch', async (path: string, options: RequestInit) => {
    calls++
    assert.equal(path, '/api/group-sharing/approvals')
    assert.equal(options.method, 'POST')
    assert.equal(new Headers(options.headers).get('X-CSRF-Token'), CSRF)
    assert.equal(
      options.body,
      JSON.stringify({
        item_id: ID,
        group_id: GROUP,
        username: 'alice',
        operation: 'share',
        item_title: 'Private map',
        group_title: 'Planning',
      }),
    )
    return Response.json(approval)
  })
  assert.deepEqual(
    await groupSharingApi.recordApproval(
      ID.toUpperCase(),
      GROUP.toUpperCase(),
      ' alice ',
      'share',
      CSRF,
      'Private map',
      'Planning',
    ),
    approval,
  )
  assert.equal(calls, 1)
  await assert.rejects(
    groupSharingApi.recordApproval(ID, '../private', 'alice', 'share', CSRF),
    /could not be verified/,
  )
  await assert.rejects(
    groupSharingApi.recordApproval(ID, GROUP, 'a/b', 'share', CSRF),
    /could not be verified/,
  )
  await assert.rejects(
    groupSharingApi.recordApproval(ID, GROUP, 'alice', 'share', ''),
    /could not be verified/,
  )
  assert.equal(calls, 1)
})

test('record approval pair sends share then unshare, one record each', async (t) => {
  browserWindow(t)
  const seen: string[] = []
  t.mock.method(globalThis, 'fetch', async (_path: string, options: RequestInit) => {
    const body = JSON.parse(String(options.body)) as { operation: string }
    seen.push(body.operation)
    return Response.json({ ...approval, operation: body.operation })
  })
  const [share, unshare] = await groupSharingApi.recordApprovalPair(
    ID,
    GROUP,
    'alice',
    CSRF,
    'Private map',
    'Planning',
  )
  assert.deepEqual(seen, ['share', 'unshare'])
  assert.equal(share.operation, 'share')
  assert.equal(unshare.operation, 'unshare')
})

test('list approvals reads the page and revoke sends no body', async (t) => {
  browserWindow(t)
  const seen: { path: string; options: RequestInit }[] = []
  t.mock.method(globalThis, 'fetch', async (path: string, options: RequestInit) => {
    seen.push({ path, options })
    if (path.endsWith('/revoke'))
      return Response.json({ ...approval, revoked: true, revoked_at: '2026-11-16T11:00:00Z' })
    return Response.json({ approvals: [approval], limited: false })
  })
  assert.deepEqual(await groupSharingApi.listApprovals(new AbortController().signal), {
    approvals: [approval],
    limited: false,
  })
  assert.equal(seen[0].path, '/api/group-sharing/approvals')
  const revoked = await groupSharingApi.revokeApproval(ID, CSRF)
  assert.equal(revoked.revoked, true)
  assert.equal(seen[1].path, `/api/group-sharing/approvals/${ID}/revoke`)
  assert.equal(seen[1].options.body, undefined)
  assert.equal(new Headers(seen[1].options.headers).get('Content-Type'), null)
  await assert.rejects(groupSharingApi.revokeApproval('../private', CSRF), /could not be verified/)
  assert.equal(seen.length, 2)
})
