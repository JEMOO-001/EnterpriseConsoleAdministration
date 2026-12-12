import assert from 'node:assert/strict'
import { test } from 'node:test'
import {
  additivePreviewSentence,
  UNSHARE_SCOPE_NOTE,
} from '../src/features/easy/sharing-preview-words.ts'

const A = 'a'.repeat(32)
const B = 'b'.repeat(32)
const C = 'c'.repeat(32)
const titles = new Map([
  [A, 'Lakes Group'],
  [B, 'Planning Group'],
  [C, 'Survey Group'],
])
const titleList = (ids: string[]) => ids.map((id) => titles.get(id) ?? id).join(', ')

test('additive share preview names the new group and the groups it keeps', () => {
  assert.equal(
    additivePreviewSentence(
      {
        operation: 'share',
        group_title: 'Planning Group',
        before_groups: [A],
        requested_groups: [A, B],
      },
      titleList,
    ),
    'Sharing with Planning Group, keeping Lakes Group.',
  )
  assert.equal(
    additivePreviewSentence(
      {
        operation: 'share',
        group_title: 'Planning Group',
        before_groups: [A, C],
        requested_groups: [A, C, B],
      },
      titleList,
    ),
    'Sharing with Planning Group, keeping Lakes Group, Survey Group.',
  )
})

test('share preview for a private item falls back to the single-group sentence', () => {
  assert.equal(
    additivePreviewSentence(
      {
        operation: 'share',
        group_title: 'Planning Group',
        before_groups: [],
        requested_groups: [B],
      },
      titleList,
    ),
    'Sharing with Planning Group.',
  )
})

test('unshare preview names the group removed and the groups that remain', () => {
  assert.equal(
    additivePreviewSentence(
      {
        operation: 'unshare',
        group_title: 'Planning Group',
        before_groups: [A, B],
        requested_groups: [A],
      },
      titleList,
    ),
    'Removing Planning Group, keeping Lakes Group.',
  )
})

test('unshare preview for the last group says the item will be private', () => {
  assert.equal(
    additivePreviewSentence(
      {
        operation: 'unshare',
        group_title: 'Planning Group',
        before_groups: [B],
        requested_groups: [],
      },
      titleList,
    ),
    'Removing Planning Group; the item will be private.',
  )
})

test('unshare scope note states only this item is removed, not its dependencies', () => {
  assert.equal(
    UNSHARE_SCOPE_NOTE,
    'Removes only this item from the group. Its layers and services stay shared.',
  )
})
