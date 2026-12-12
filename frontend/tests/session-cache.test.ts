import assert from 'node:assert/strict'
import { test } from 'node:test'
import { QueryClient } from '@tanstack/react-query'
import type { AuthStatus } from '../src/api/auth-types.ts'
import { purgeSessionQueries } from '../src/features/auth/session-cache.ts'

const easyPrivateFeatures = [
  'alerts-status',
  'incident-openings',
  'easy-changes',
  'groups-mine',
  'group-detail',
  'user-trace',
  'easy-share-groups',
  'easy-share-dependencies',
  'easy-share-approvals',
  'easy-monitoring-health-jobs',
  'easy-monitoring-alert-history',
  'easy-monitoring-health-traces',
]
const easyContentFeatures = [
  'content-detail',
  'content-total',
  'easy-investigate-items',
  'easy-share-items',
  'easy-share-preselected',
]

const features = [
  ...easyPrivateFeatures,
  ...easyContentFeatures,
  'item-sharing',
  'content',
  'item',
  'dependencies',
  'access',
  'users',
  'user',
  'groups',
  'group',
  'group-members',
  'roles',
  'traces',
  'trace',
  'performance',
  'jobs',
  'schedules',
  'self-health',
  'inventory',
  'inventory-run',
  'inventory-collector',
  'logs',
  'monitoring-sources',
  'monitoring-reports',
  'monitoring-report',
  'monitoring-latest',
  'monitoring-collector',
  'metric-collector',
  'metric-latest',
  'usage-history-series',
  'usage-history',
  'database-sources',
  'database-metrics',
  'host-sources',
  'host-metrics',
]

function status(state: AuthStatus['state'], context_id = 'current-context'): AuthStatus {
  return {
    state,
    context_id,
    csrf_token: 'synthetic-csrf',
    portal_url: 'https://fixture.test/portal',
    identity:
      state === 'authenticated'
        ? { username: 'synthetic-user', full_name: '', role: 'org_user', org_id: null }
        : null,
    expires_at: state === 'authenticated' ? '2030-01-01T00:00:00Z' : null,
    idle_timeout_minutes: 15,
  }
}

test('polled expiry with the same context removes all private result families and cancels late reads', async () => {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  const signedIn = status('authenticated')
  for (const feature of features)
    client.setQueryData([feature, signedIn.context_id, 'item'], {
      privateTitle: 'Synthetic private item',
    })
  client.setQueryData(['health-overview'], { public: true })
  await purgeSessionQueries(client, signedIn)
  assert.equal(client.getQueryCache().findAll().length, features.length + 1)

  const aborted = new Set<string>()
  const pending = [
    'item',
    'trace',
    'performance',
    'inventory-run',
    'logs',
    'monitoring-report',
    'monitoring-latest',
    'database-metrics',
    'usage-history',
    'metric-latest',
  ].map((feature) =>
    client
      .fetchQuery({
        queryKey: [feature, signedIn.context_id, 'late-result'],
        queryFn: ({ signal }) =>
          new Promise((_, reject) => {
            signal.addEventListener(
              'abort',
              () => {
                aborted.add(feature)
                reject(new Error('cancelled'))
              },
              { once: true },
            )
          }),
      })
      .catch(() => undefined),
  )
  await purgeSessionQueries(client, {
    ...signedIn,
    state: 'expired',
    identity: null,
    expires_at: null,
  })
  await Promise.all(pending)
  assert.deepEqual([...aborted].sort(), [
    'database-metrics',
    'inventory-run',
    'item',
    'logs',
    'metric-latest',
    'monitoring-latest',
    'monitoring-report',
    'performance',
    'trace',
    'usage-history',
  ])
  assert.deepEqual(
    client
      .getQueryCache()
      .findAll()
      .map((query) => query.queryKey),
    [['health-overview']],
  )
  client.clear()
})

test('switching contexts keeps new results while an unverifiable connection clears content only', async () => {
  const client = new QueryClient()
  for (const feature of features) {
    client.setQueryData([feature, 'old-context'], 'old private result')
    client.setQueryData([feature, 'current-context'], 'current result')
  }
  client.setQueryData(['auth-session'], status('anonymous'))
  await purgeSessionQueries(client, status('authenticated'))
  for (const feature of features) {
    assert.equal(client.getQueryData([feature, 'old-context']), undefined)
    assert.equal(client.getQueryData([feature, 'current-context']), 'current result')
  }
  await purgeSessionQueries(client)
  assert.deepEqual(
    client
      .getQueryCache()
      .findAll()
      .map((query) => query.queryKey),
    [['auth-session']],
  )
  client.clear()
})

test('anonymous verification clears directory and operation evidence even with unchanged context', async () => {
  const client = new QueryClient()
  for (const feature of features)
    client.setQueryData([feature, 'current-context'], 'observed result')
  client.setQueryData(['health-overview'], 'public health')
  await purgeSessionQueries(client, status('anonymous'))
  for (const feature of [
    ...easyPrivateFeatures,
    'item-sharing',
    'users',
    'user',
    'groups',
    'group',
    'group-members',
    'roles',
    'traces',
    'trace',
    'performance',
    'jobs',
    'schedules',
    'self-health',
    'inventory',
    'inventory-run',
    'inventory-collector',
    'logs',
    'monitoring-sources',
    'monitoring-reports',
    'monitoring-report',
    'monitoring-latest',
    'database-sources',
    'database-metrics',
    'host-sources',
    'host-metrics',
  ])
    assert.equal(client.getQueryData([feature, 'current-context']), undefined)
  for (const feature of ['content', 'item', 'dependencies', 'access', ...easyContentFeatures])
    assert.equal(client.getQueryData([feature, 'current-context']), 'observed result')
  assert.equal(client.getQueryData(['health-overview']), 'public health')
  client.clear()
})
