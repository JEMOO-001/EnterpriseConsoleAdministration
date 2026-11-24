import assert from 'node:assert/strict'
import { test } from 'node:test'
import type { DependencySharingPlan } from '../src/api/group-sharing-dependencies.ts'
import type { SharingApplyView, SharingRequestView } from '../src/api/group-sharing.ts'
import {
  approvableTargets,
  dependencyPlanReasonText,
  dependencyShareTargets,
  groupSharingWords,
  planCounts,
  runDependencyShare,
  shareTargets,
  type DependencyShareApi,
  type DependencyShareTarget,
} from '../src/features/easy/dependency-sharing.ts'

const ID = 'a'.repeat(32)
const GROUP = 'b'.repeat(32)
const DEP = 'c'.repeat(32)
const LAYER = 'd'.repeat(32)

function row(overrides: Record<string, unknown>) {
  return {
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
    ...overrides,
  }
}
const plan = {
  item_id: ID,
  group_id: GROUP,
  username: 'alice',
  root: row({}),
  dependencies: [
    row({ key: DEP, item_id: DEP, title: 'Owned map', depth: 1 }),
    row({
      key: LAYER,
      item_id: LAYER,
      title: 'Owned layer',
      item_type: 'Feature Service',
      depth: 1,
      plan: 'blocked',
      plan_reason: 'unsupported_type',
      note: 'Governed sharing supports Web Map and Web Mapping Application items only.',
    }),
    row({
      key: 'e'.repeat(32),
      item_id: 'e'.repeat(32),
      title: 'Org map',
      depth: 1,
      group_sharing: 'not_shared',
      plan: 'none',
      plan_reason: 'broad_sharing',
      note: 'Shared with everyone in the organization.',
    }),
  ],
  dependencies_truncated: false,
  checked_at: '2026-11-14T07:47:00Z',
  scope: 'synthetic',
  sharing_applied: false,
  effective_access_tested: false,
  limitations: ['Read-only plan only.'],
} as unknown as DependencySharingPlan

test('share targets are the plan rows to share, root first', () => {
  assert.deepEqual(shareTargets(plan), [
    { itemId: ID, title: 'Root map', itemType: 'Web Map' },
    { itemId: DEP, title: 'Owned map', itemType: 'Web Map' },
  ])
  const untitled = {
    ...plan,
    root: row({ title: null }),
  } as unknown as DependencySharingPlan
  assert.equal(shareTargets(untitled)[0].title, 'Untitled item')
})

test('a row shared with other groups but not the target is a share target', () => {
  // The backend shape for that row under additive sharing: `share` with no
  // reason — the batch shares it and keeps the other groups.
  const elsewhere = {
    ...plan,
    dependencies: [
      row({
        key: DEP,
        item_id: DEP,
        title: 'Shared elsewhere',
        depth: 1,
        note: 'Not shared with the selected group yet; sharing adds this group and keeps any others.',
      }),
    ],
  } as unknown as DependencySharingPlan
  assert.deepEqual(shareTargets(elsewhere), [
    { itemId: ID, title: 'Root map', itemType: 'Web Map' },
    { itemId: DEP, title: 'Shared elsewhere', itemType: 'Web Map' },
  ])
})

test('approvable targets add rows blocked only by a missing grant or approval', () => {
  const withUngranted = {
    ...plan,
    dependencies: [
      ...plan.dependencies,
      row({
        key: 'f'.repeat(32),
        item_id: 'f'.repeat(32),
        title: 'Ungranted layer',
        item_type: 'Feature Service',
        depth: 1,
        plan: 'blocked',
        plan_reason: 'not_granted',
        note: 'No Console grant or in-Console approval covers sharing this item.',
      }),
    ],
  } as unknown as DependencySharingPlan
  // The unsupported-type and org-shared rows stay out: only the missing
  // grant/approval row joins the share rows, so the batch confirm can approve it.
  assert.deepEqual(approvableTargets(withUngranted), [
    { itemId: ID, title: 'Root map', itemType: 'Web Map' },
    { itemId: DEP, title: 'Owned map', itemType: 'Web Map' },
    { itemId: 'f'.repeat(32), title: 'Ungranted layer', itemType: 'Feature Service' },
  ])
  assert.match(dependencyPlanReasonText.not_granted, /approval/)
})

test('share preview lists the dependencies, not the root item itself', () => {
  assert.deepEqual(dependencyShareTargets(plan, ID), [
    { itemId: DEP, title: 'Owned map', itemType: 'Web Map' },
  ])
  const rootOnly = {
    ...plan,
    dependencies: [],
  } as unknown as DependencySharingPlan
  assert.deepEqual(dependencyShareTargets(rootOnly, ID), [])
})

test('shared-with-other-groups no longer states the private-item rule', () => {
  assert.match(
    dependencyPlanReasonText.shared_with_other_groups,
    /adds this group and keeps the others/,
  )
  assert.doesNotMatch(dependencyPlanReasonText.shared_with_other_groups, /no groups yet/)
  // Already shared with the target still blocks: nothing to do.
  assert.match(dependencyPlanReasonText.already_shared, /Already shared/)
})

test('plan counts split share, already-working and blocked rows', () => {
  assert.deepEqual(planCounts(plan), { total: 4, share: 2, none: 1, blocked: 1 })
})

test('group sharing words and block reasons stay plain', () => {
  assert.equal(groupSharingWords('shared'), 'Shared with this group')
  assert.equal(groupSharingWords('not_shared'), 'Not shared with this group')
  assert.equal(groupSharingWords('unknown'), 'Sharing unknown')
  for (const reason of Object.keys(dependencyPlanReasonText)) {
    assert.equal(
      typeof dependencyPlanReasonText[reason as keyof typeof dependencyPlanReasonText],
      'string',
    )
    assert.ok(dependencyPlanReasonText[reason as keyof typeof dependencyPlanReasonText].length > 10)
  }
  assert.match(dependencyPlanReasonText.unsupported_type, /Web Map/)
  assert.match(dependencyPlanReasonText.fenced, /Fenced/)
})

function view(overrides: Partial<SharingRequestView>): SharingRequestView {
  return {
    id: 'f'.repeat(32),
    preview_id: 'f'.repeat(32),
    operation: 'share',
    state: 'preview',
    item_id: ID,
    item_title: 'Root map',
    item_type: 'Web Map',
    group_id: GROUP,
    group_title: 'Planning',
    group_owner: 'alice',
    group_access: 'org',
    username: 'alice',
    membership: 'reported_member',
    memberships_truncated: false,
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
    ...overrides,
  }
}
function outcome(overrides: Partial<SharingApplyView>): SharingApplyView {
  return {
    request: view({}),
    native_receipt: 'accepted',
    recheck: 'verified',
    recheck_checked_at: '2026-11-14T07:48:00Z',
    limitations: ['A native receipt is Portal’s reply to one request.'],
    ...overrides,
  }
}
function fakeApi(
  behaviour: (itemId: string) => {
    preview?: Error | null
    receipt?: 'accepted' | 'refused' | 'unknown'
    recheck?: 'verified' | 'unverified'
  },
): { api: DependencyShareApi; calls: string[] } {
  const calls: string[] = []
  return {
    calls,
    api: {
      async preview(itemId: string) {
        calls.push(`preview:${itemId}`)
        const step = behaviour(itemId)
        if (step.preview) throw step.preview
        return view({ id: itemId, item_id: itemId })
      },
      async apply(identifier: string) {
        calls.push(`apply:${identifier}`)
        const step = behaviour(identifier)
        return outcome({
          native_receipt: step.receipt ?? 'accepted',
          recheck: step.recheck ?? 'verified',
        })
      },
    },
  }
}

test('batch share applies each item in turn and reports verified and unverified', async () => {
  const { api, calls } = fakeApi((itemId) => ({
    recheck: itemId === ID ? 'verified' : 'unverified',
  }))
  const targets: DependencyShareTarget[] = [
    { itemId: ID, title: 'Root map', itemType: 'Web Map' },
    { itemId: DEP, title: 'Owned map', itemType: 'Web Map' },
  ]
  const results = await runDependencyShare(targets, GROUP, 'alice', 'csrf', api)
  assert.deepEqual(
    results.map((entry) => entry.status),
    ['accepted_verified', 'accepted_unverified'],
  )
  assert.deepEqual(
    results.map((entry) => entry.itemType),
    ['Web Map', 'Web Map'],
  )
  assert.deepEqual(calls, [`preview:${ID}`, `apply:${ID}`, `preview:${DEP}`, `apply:${DEP}`])
  assert.equal(
    results[1].detail,
    'Portal accepted the share, but the recheck could not confirm it — open the item to check.',
  )
})

test('batch share keeps going after a preview failure and reports refused and unknown', async () => {
  const { api } = fakeApi((itemId) => {
    if (itemId === DEP) return { preview: new Error('GROUP_SHARING_ITEM_FENCED') }
    if (itemId === ID) return { receipt: 'refused' }
    return { receipt: 'unknown' }
  })
  const targets: DependencyShareTarget[] = [
    { itemId: ID, title: 'Root map', itemType: 'Web Map' },
    { itemId: DEP, title: 'Owned map', itemType: 'Web Map' },
    { itemId: LAYER, title: 'Third map', itemType: 'Web Map' },
  ]
  const results = await runDependencyShare(targets, GROUP, 'alice', 'csrf', api)
  assert.deepEqual(
    results.map((entry) => entry.status),
    ['refused', 'failed', 'failed'],
  )
  assert.equal(results[1].detail, 'GROUP_SHARING_ITEM_FENCED')
  assert.match(results[2].detail, /unknown/)
})

test('batch share reports a preview that can no longer be applied', async () => {
  const api: DependencyShareApi = {
    async preview() {
      return view({ apply_available: false })
    },
    async apply() {
      throw new Error('must not be called')
    },
  }
  const results = await runDependencyShare(
    [{ itemId: ID, title: 'Root map', itemType: 'Web Map' }],
    GROUP,
    'alice',
    'csrf',
    api,
  )
  assert.equal(results[0].status, 'failed')
  assert.match(results[0].detail, /can no longer be applied/)
})
