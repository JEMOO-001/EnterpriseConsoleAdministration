import assert from 'node:assert/strict'
import { describe, it } from 'node:test'
import type { PortalUser } from '../src/api/directory-types.ts'
import { USER_LISTBOX_CAP, filterUsers } from '../src/features/easy/item-details/user-filter.ts'

function user(username: string, fullName: string | null = null): PortalUser {
  return {
    username,
    full_name: fullName,
    role: null,
    role_id: null,
    access: 'org',
    provider: null,
    disabled: false,
    last_login_ms: null,
    created_ms: null,
    org_id: null,
  }
}

describe('filterUsers', () => {
  const users = [
    user('portal.admin', 'Alex Morgan'),
    user('bob', 'Bob Smith'),
    user('sam', 'Sam Lee'),
  ]

  it('matches full name or username, case-insensitively', () => {
    assert.deepEqual(
      filterUsers(users, 'alex').map((entry) => entry.username),
      ['portal.admin'],
    )
    assert.deepEqual(
      filterUsers(users, 'BOB').map((entry) => entry.username),
      ['bob'],
    )
    assert.deepEqual(
      filterUsers(users, 'a').map((entry) => entry.username),
      ['portal.admin', 'sam'],
    )
  })

  it('returns everyone on an empty query and nothing on no match', () => {
    assert.equal(filterUsers(users, '').length, 3)
    assert.equal(filterUsers(users, '   ').length, 3)
    assert.deepEqual(filterUsers(users, 'zzz'), [])
  })

  it('caps the listbox so hundreds of users never render at once', () => {
    const many = Array.from({ length: USER_LISTBOX_CAP + 40 }, (_, index) => user(`user${index}`))
    assert.equal(filterUsers(many, '').length, USER_LISTBOX_CAP)
  })
})
