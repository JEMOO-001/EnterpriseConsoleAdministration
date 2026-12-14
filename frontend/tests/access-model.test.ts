import assert from 'node:assert/strict'
import test from 'node:test'
import { can, TAB_NEEDS } from '../src/features/jean/access-model.ts'

const identity = (capabilities: string[]) => ({
  username: 'pat',
  full_name: 'Pat',
  role: 'org_publisher',
  org_id: null,
  capabilities,
})

test('a person is offered only what their Portal role reported', () => {
  assert.equal(can(identity([]), 'people'), false)
  assert.equal(can(identity(['people', 'people:disable']), 'people:disable'), true)
  assert.equal(can(identity(['people']), 'people:delete_user'), false)
  assert.equal(can(identity(['admin']), 'admin'), true)
})

test('signed out or missing capabilities offer nothing', () => {
  assert.equal(can(undefined, 'admin'), false)
  assert.equal(can(null, 'people'), false)
  assert.equal(can({ ...identity([]), capabilities: undefined as never }, 'admin'), false)
})

test('every top-bar tab has a rule and the open ones need nothing', () => {
  assert.equal(TAB_NEEDS['/items'], null)
  assert.equal(TAB_NEEDS['/people'], 'people')
  assert.equal(TAB_NEEDS['/servers'], 'admin')
})
