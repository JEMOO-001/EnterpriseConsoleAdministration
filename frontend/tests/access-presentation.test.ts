import assert from 'node:assert/strict'
import { test } from 'node:test'
import type { AccessReport } from '../src/api/content-types.ts'
import { accessOverview, accessStepPresentation } from '../src/features/access/presentation.ts'

function step(fields: Partial<AccessReport['steps'][number]> = {}): AccessReport['steps'][number] {
  return {
    node_key: 'a'.repeat(32),
    title: 'أراضي المطارات',
    path: ['Application', 'أراضي المطارات'],
    finding: 'unknown',
    evidence: 'Observed evidence',
    next_step: 'Review the item',
    matched_groups: [],
    group_evidence: 'observed',
    groups_truncated: false,
    ...fields,
  }
}

function report(fields: Partial<AccessReport> = {}): AccessReport {
  return {
    item_id: 'a'.repeat(32),
    audience: 'named_user',
    username: 'reader',
    verdict: 'incomplete',
    subject: null,
    steps: [],
    limitations: [],
    effective_access_tested: false,
    checked_at: '2026-10-10T00:00:00Z',
    scope: 'Synthetic operator',
    ...fields,
  }
}

test('private and shared unknown findings remain review items rather than a denied-access claim', () => {
  const privateItem = accessStepPresentation(step({ observed_sharing: 'private' }))
  assert.equal(privateItem.label, 'Private item — review access')
  assert.match(privateItem.description, /Privileged access has not been checked/)
  const groupItem = accessStepPresentation(step({ observed_sharing: 'shared' }))
  assert.equal(groupItem.label, 'Group access not confirmed')
  assert.match(groupItem.description, /was not confirmed/)
  const summary = accessOverview(
    report({
      steps: [step({ observed_sharing: 'private' }), step({ observed_sharing: 'shared' })],
    }),
  )
  assert.deepEqual(summary.counts, { passed: 0, restricted: 0, review: 2 })
  assert.equal(summary.title, 'Some access checks need review')
})

test('confirmed sharing restrictions and satisfied prerequisites stay separate', () => {
  const summary = accessOverview(
    report({
      verdict: 'blocked_by_sharing',
      steps: [step({ finding: 'sharing_blocks' }), step({ finding: 'sharing_allows' }), step()],
    }),
  )
  assert.deepEqual(summary.counts, { passed: 1, restricted: 1, review: 1 })
  assert.equal(summary.title, 'Sharing needs attention')
  assert.equal(
    accessStepPresentation(step({ finding: 'sharing_blocks' })).label,
    'Sharing restriction',
  )
  const passed = accessStepPresentation(
    step({ finding: 'sharing_allows', observed_sharing: 'public' }),
  )
  assert.match(passed.description, /Service access still needs testing/)
})

test('older or unavailable references do not infer sharing by parsing evidence text', () => {
  const legacy = accessStepPresentation(step({ evidence: 'Private sharing with a hidden group' }))
  assert.equal(legacy.label, 'More information needed')
  const unavailable = accessStepPresentation(step({ observed_sharing: null, item_type: null }))
  assert.deepEqual(unavailable, legacy)
})

test('a disabled account is prominent even when all sharing prerequisites match', () => {
  const summary = accessOverview(
    report({
      verdict: 'sharing_consistent',
      steps: [step({ finding: 'sharing_allows' })],
      subject: {
        username: 'reader',
        status: 'observed',
        disabled: true,
        org_id: 'synthetic-org',
        group_count: 1,
        groups_truncated: false,
        checked_at: null,
        notes: [],
      },
    }),
  )
  assert.equal(summary.title, 'This account is disabled')
  assert.deepEqual(summary.counts, { passed: 1, restricted: 0, review: 0 })
})
