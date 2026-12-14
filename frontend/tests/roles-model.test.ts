import assert from 'node:assert/strict'
import test from 'node:test'
import { withoutPerson, withPerson } from '../src/features/jean/roles-model.ts'

test('adding a person keeps the list sorted and replaces a repeated name', () => {
  let list = withPerson([], ' bob ', 'viewer')
  list = withPerson(list, 'alice', 'operator')
  list = withPerson(list, 'bob', 'operator')
  assert.deepEqual(list, [
    { username: 'alice', role: 'operator' },
    { username: 'bob', role: 'operator' },
  ])
})

test('a blank name changes nothing and a person can be removed', () => {
  const list = [{ username: 'alice', role: 'viewer' as const }]
  assert.equal(withPerson(list, '   ', 'operator'), list)
  assert.deepEqual(withoutPerson(list, 'alice'), [])
})
