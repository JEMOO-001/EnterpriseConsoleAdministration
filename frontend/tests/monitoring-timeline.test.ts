import assert from 'node:assert/strict'
import { test } from 'node:test'
import { timeline } from '../src/features/monitoring/timeline.ts'

test('source endings preserve irregular time spacing and leave missing points as gaps', () => {
  const result = timeline([
    { end_at: '2026-10-08T00:00:00Z', value: 0.25, missing: null },
    { end_at: '2026-10-08T00:10:00Z', value: null, missing: 'not_reported' },
    { end_at: '2026-10-08T01:00:00Z', value: 0.75, missing: null },
  ])!
  assert.equal(result.segments.length, 2)
  assert.deepEqual(
    result.segments.map((segment) => segment[0].x),
    [50, 680],
  )
  assert.equal(result.segments[0][0].y, 175 - 0.25 * 145)
})

test('all missing data has no chart; a reported zero remains an actual point', () => {
  assert.equal(
    timeline([{ end_at: '2026-10-08T00:00:00Z', value: null, missing: 'invalid_value' }]),
    null,
  )
  const result = timeline([{ end_at: '2026-10-08T00:00:00Z', value: 0, missing: null }])!
  assert.deepEqual(result.segments, [[{ x: 50, y: 175 }]])
})
