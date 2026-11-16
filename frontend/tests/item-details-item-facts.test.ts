import assert from 'node:assert/strict'
import { describe, it } from 'node:test'
import { folderText } from '../src/features/easy/item-details/item-facts.ts'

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
