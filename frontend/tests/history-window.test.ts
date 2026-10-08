import assert from 'node:assert/strict'
import test from 'node:test'
import { historyWindow, utcField } from '../src/features/monitoring/history-window.ts'

test('history windows align to UTC rather than the browser timezone', () => {
  assert.deepEqual(historyWindow('five_minutes', 1, '2026-10-08T18:19'), {
    from_time: '2026-10-07T18:15:00.000Z',
    to_time: '2026-10-08T18:15:00.000Z',
  })
  assert.deepEqual(historyWindow('hourly', 7, '2026-10-08T18:59'), {
    from_time: '2026-10-01T18:00:00.000Z',
    to_time: '2026-10-08T18:00:00.000Z',
  })
})

test('history windows keep UTC length across leap day and daylight-saving transitions', () => {
  assert.equal(
    historyWindow('hourly', 1, '2024-03-01T02:30')?.from_time,
    '2024-02-29T02:00:00.000Z',
  )
  assert.equal(
    historyWindow('hourly', 7, '2026-03-29T02:30')?.from_time,
    '2026-03-22T02:00:00.000Z',
  )
  assert.equal(utcField(new Date('2026-10-08T21:08:04Z')), '2026-10-08T21:08')
})

test('the longest selectable windows remain within the backend bucket limit', () => {
  for (const [resolution, days, width] of [
    ['hourly', 90, 3600000],
    ['five_minutes', 7, 300000],
  ] as const) {
    const range = historyWindow(resolution, days, '2026-10-08T18:59')!
    assert.ok((Date.parse(range.to_time) - Date.parse(range.from_time)) / width <= 4096)
  }
  for (const days of [0, -1, 1.5, 91, Infinity])
    assert.equal(historyWindow('hourly', days, '2026-10-08T18:59'), null)
  assert.equal(historyWindow('five_minutes', 30, '2026-10-08T18:59'), null)
  assert.equal(historyWindow('hourly', 1, '2026-10-08T18:59+03:00'), null)
})
