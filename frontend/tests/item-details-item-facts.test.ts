import assert from 'node:assert/strict'
import { describe, it } from 'node:test'
import { buildItemSummary, folderText } from '../src/features/easy/item-details/item-facts.ts'

describe('folderText', () => {
  it('shows a dash for the root folder, which genuinely has no folder', () => {
    assert.equal(folderText(''), '—')
  })

  it('names the failure when the folder could not be loaded, never a dash', () => {
    assert.equal(folderText(null), 'Could not load')
  })

  it('passes a known folder title through unchanged', () => {
    assert.equal(folderText('Lakes'), 'Lakes')
  })
})

describe('buildItemSummary', () => {
  const base = {
    itemType: 'Web Map',
    username: 'portaladmin',
    groupCount: 1,
    verifiedDependencies: 0,
    totalDependencies: 8,
  }
  it('states the block, the group count and the verified count in one sentence', () => {
    assert.equal(
      buildItemSummary({ ...base, verdict: 'blocked' }),
      'portaladmin cannot reach this Web Map; shared with 1 group, 0 of 8 dependencies verified.',
    )
  })

  it('states the reach when nothing is blocked', () => {
    assert.equal(
      buildItemSummary({ ...base, verdict: 'can_reach', verifiedDependencies: 8 }),
      'portaladmin can reach this Web Map and its dependencies; shared with 1 group, 8 of 8 dependencies verified.',
    )
  })

  it('says the check was incomplete instead of claiming a verdict', () => {
    assert.equal(
      buildItemSummary({ ...base, verdict: null }),
      'Sharing for portaladmin could not be fully checked; shared with 1 group, 0 of 8 dependencies verified.',
    )
  })
})
