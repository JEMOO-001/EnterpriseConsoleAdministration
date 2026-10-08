import assert from 'node:assert/strict'
import { test } from 'node:test'
import { databaseValue } from '../src/features/monitoring/database-value.ts'

test('native signed-64-bit counters remain exact through browser display', () => {
  assert.equal(
    databaseValue({ exact_value: '9223372036854775807', missing: null }),
    '9,223,372,036,854,775,807',
  )
  assert.equal(databaseValue({ exact_value: '0', missing: null }), '0')
})
test('missing and invalid native values remain distinct from zero', () => {
  assert.equal(databaseValue({ exact_value: null, missing: 'not_reported' }), 'Not reported')
  assert.equal(
    databaseValue({ exact_value: null, missing: 'invalid_value' }),
    'Invalid source value',
  )
})
