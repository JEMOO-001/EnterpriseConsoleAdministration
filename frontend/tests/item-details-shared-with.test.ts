import assert from 'node:assert/strict'
import { describe, it } from 'node:test'
import type { PortalGroup } from '../src/api/directory-types.ts'
import type { ItemSharingReport } from '../src/api/item-sharing.ts'
import {
  buildSharedWith,
  groupAccessWords,
  missingGroupIds,
  sharingLabel,
} from '../src/features/easy/item-details/shared-with-model.ts'

function group(overrides: Partial<PortalGroup> = {}): PortalGroup {
  return {
    id: '1'.repeat(32),
    title: 'AirPorts',
    owner: 'Sam',
    access: 'private',
    snippet: null,
    org_id: null,
    created_ms: null,
    modified_ms: null,
    is_invitation_only: true,
    is_view_only: false,
    member_count: 3,
    member_type: 'member',
    ...overrides,
  }
}

function sharing(overrides: Partial<ItemSharingReport> = {}): ItemSharingReport {
  return {
    item_id: 'a'.repeat(32),
    title: 'Lakes App',
    sharing: 'shared',
    groups: [{ id: '1'.repeat(32), title: 'AirPorts' }],
    group_evidence: 'observed',
    groups_truncated: false,
    sharing_complete: false,
    effective_access_tested: false,
    scope: 'test',
    checked_at: new Date().toISOString(),
    limitations: ['Sharing prerequisites only.'],
    ...overrides,
  }
}

describe('buildSharedWith', () => {
  it('merges the sharing groups with the signed-in user list in one pass', () => {
    const model = buildSharedWith(sharing(), [group()], [])
    assert.equal(model.rows.length, 1)
    assert.deepEqual(model.rows[0], {
      id: '1'.repeat(32),
      title: 'AirPorts',
      owner: 'Sam',
      memberCount: 3,
      memberType: 'member',
      isMember: true,
      unknown: false,
    })
    assert.equal(model.audience, 'Not shared with Everyone or the Organization')
  })

  it('uses per-group detail for groups the list missed, and keeps unknown ones by title', () => {
    const second = group({
      id: '2'.repeat(32),
      title: 'Lakes Sector',
      owner: 'portal.admin',
      member_count: 5,
      member_type: 'owner',
    })
    const report = sharing({
      groups: [
        { id: '1'.repeat(32), title: 'AirPorts' },
        { id: '2'.repeat(32), title: 'Lakes Sector' },
        { id: '3'.repeat(32), title: 'Ghost Group' },
      ],
    })
    const model = buildSharedWith(report, [], [second])
    assert.equal(model.rows.length, 3)
    assert.equal(model.rows[0].unknown, true)
    assert.equal(model.rows[0].owner, null)
    assert.equal(model.rows[0].isMember, false)
    assert.equal(model.rows[1].owner, 'portal.admin')
    assert.equal(model.rows[1].isMember, true)
    assert.equal(model.rows[2].title, 'Ghost Group')
    assert.equal(model.rows[2].unknown, true)
  })

  it('states the audience honestly for every sharing level', () => {
    assert.equal(
      buildSharedWith(sharing({ sharing: 'public', groups: [] }), [], []).audience,
      'Shared with Everyone (Public)',
    )
    assert.equal(
      buildSharedWith(sharing({ sharing: 'org', groups: [] }), [], []).audience,
      'Shared with the Organization',
    )
    assert.equal(
      buildSharedWith(sharing({ sharing: 'private', groups: [] }), [], []).audience,
      'Not shared with anyone',
    )
  })
})

describe('sharingLabel', () => {
  it('labels every sharing level for the pill', () => {
    assert.equal(sharingLabel(sharing()), 'Shared with 1 group')
    assert.equal(
      sharingLabel(
        sharing({
          groups: [
            { id: '1'.repeat(32), title: 'AirPorts' },
            { id: '2'.repeat(32), title: 'Lakes Sector' },
          ],
        }),
      ),
      'Shared with 2 groups',
    )
    assert.equal(sharingLabel(sharing({ sharing: 'private', groups: [] })), 'Private')
    assert.equal(sharingLabel(sharing({ sharing: 'public', groups: [] })), 'Public')
    assert.equal(sharingLabel(sharing({ sharing: 'org', groups: [] })), 'Organization')
    assert.equal(sharingLabel(sharing({ sharing: 'unknown', groups: [] })), 'Unknown')
  })
})

describe('groupAccessWords', () => {
  it('says Private with no groups and lists group titles otherwise', () => {
    assert.equal(groupAccessWords([]), 'Private')
    assert.equal(groupAccessWords([{ title: 'AirPorts' }]), '1 group — AirPorts')
    assert.equal(
      groupAccessWords([{ title: 'AirPorts' }, { title: 'Lakes Sector' }]),
      '2 groups — AirPorts · Lakes Sector',
    )
  })
})

describe('missingGroupIds', () => {
  const shared = [{ id: '1'.repeat(32) }, { id: '2'.repeat(32) }]

  it('returns only the shared groups the mine list missed', () => {
    assert.deepEqual(missingGroupIds(shared, [group()], false), ['2'.repeat(32)])
    assert.deepEqual(missingGroupIds(shared, [group(), group({ id: '2'.repeat(32) })], false), [])
  })

  it('returns nothing while the mine list is still loading', () => {
    assert.deepEqual(missingGroupIds(shared, null, false), [])
  })

  it('falls back to per-group detail for every shared group once the list has failed', () => {
    assert.deepEqual(missingGroupIds(shared, null, true), ['1'.repeat(32), '2'.repeat(32)])
  })
})
