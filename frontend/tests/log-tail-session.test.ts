import assert from 'node:assert/strict'
import { test } from 'node:test'
import { QueryClient } from '@tanstack/react-query'
import { notifyTailSessionEnded } from '../src/api/log-tail.ts'
import { purgeSessionQueries } from '../src/features/auth/session-cache.ts'

test('tail credential rejection triggers the shared expiry path and removes private evidence', async () => {
  const client = new QueryClient()
  for (const feature of [
    'logs',
    'monitoring-report',
    'monitoring-latest',
    'database-metrics',
    'host-metrics',
  ])
    client.setQueryData([feature, 'current'], 'private evidence')
  client.setQueryData(['health-overview'], 'public health')
  const events = new EventTarget()
  let purged: Promise<void> | undefined
  events.addEventListener('console-session-expired', () => {
    purged = purgeSessionQueries(client)
  })
  notifyTailSessionEnded(4401, events)
  await purged
  assert.deepEqual(
    client
      .getQueryCache()
      .findAll()
      .map((query) => query.queryKey),
    [['health-overview']],
  )
  client.clear()
})

test('a source timeout or ordinary tail stop does not expire a valid Console account', () => {
  const events = new EventTarget()
  let expired = false
  events.addEventListener('console-session-expired', () => {
    expired = true
  })
  for (const code of [1000, 4400, 4408, 4409, 4429, 4503, 1006])
    assert.equal(notifyTailSessionEnded(code, events), false)
  assert.equal(expired, false)
})
