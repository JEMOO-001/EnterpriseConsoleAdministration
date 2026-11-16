import assert from 'node:assert/strict'
import { test, type TestContext } from 'node:test'

// QueryObserver results through the real query options and API client; the panel is not mounted.
// Query-core fixes browser defaults (such as retries) when first loaded, so load it with a window.
Object.defineProperty(globalThis, 'window', { configurable: true, value: new EventTarget() })
const query = await import('@tanstack/react-query')
const { focusManager, onlineManager, QueryClient, QueryObserver } = query
const sharing = await import('../src/features/easy/item-sharing-query.ts')
const { itemSharingQuery, settledItemSharing } = sharing

const ID = 'a'.repeat(32)
const report = {
  item_id: ID,
  sharing: 'shared',
  groups: [{ id: 'b'.repeat(32), title: 'Operations' }],
  group_evidence: 'observed',
  groups_truncated: false,
  sharing_complete: false,
  effective_access_tested: false,
  scope: 'Signed-in Portal user alice',
  checked_at: '2026-10-22T05:30:00Z',
  limitations: ['Visible groups only.'],
}

function harness(t: TestContext) {
  // No garbage-collection timers outlive the test; read behavior is unchanged.
  const client = new QueryClient({ defaultOptions: { queries: { gcTime: Infinity } } })
  // Mounting subscribes the client to the real online and focus managers.
  client.mount()
  const reads: ((response: Response) => void)[] = []
  const subscriptions: (() => void)[] = []
  const read = () => new Promise<Response>((resolve) => reads.push(resolve))
  t.mock.method(globalThis, 'fetch', read)
  t.after(() => {
    for (const unsubscribe of subscriptions) unsubscribe()
    client.unmount()
    client.clear()
    onlineManager.setOnline(true)
    focusManager.setFocused(undefined)
  })
  return { client, reads, subscriptions }
}

const tick = () => new Promise<void>((resolve) => setImmediate(resolve))
async function until(check: () => boolean) {
  for (let turn = 0; turn < 200 && !check(); turn++) await tick()
  assert.ok(check())
}
async function turns() {
  for (let turn = 0; turn < 20; turn++) await tick()
}

test('offline browser status neither pauses a sharing read nor shows or replays old evidence', async (t) => {
  const { client, reads, subscriptions } = harness(t)
  const anonymous = new QueryObserver(client, itemSharingQuery('ctx', ID, false))
  const stopAnonymous = anonymous.subscribe(() => undefined)
  await turns()
  assert.equal(reads.length, 0)
  stopAnonymous()

  const observer = new QueryObserver(client, itemSharingQuery('ctx', ID, true))
  const statuses: string[] = []
  subscriptions.push(observer.subscribe((result) => statuses.push(result.fetchStatus)))
  await until(() => reads.length === 1)
  assert.equal(settledItemSharing(observer.getCurrentResult(), true), undefined)
  reads[0](Response.json(report))
  await until(() => observer.getCurrentResult().fetchStatus === 'idle')
  assert.deepEqual(settledItemSharing(observer.getCurrentResult(), true), {
    ...report,
    title: null,
  })
  assert.equal(settledItemSharing(observer.getCurrentResult(), false), undefined)

  onlineManager.setOnline(false)
  void observer.refetch()
  // The explicit refresh is sent now; the earlier report is withheld and refresh stays busy.
  await until(() => reads.length === 2)
  assert.equal(observer.getCurrentResult().fetchStatus, 'fetching')
  assert.equal(settledItemSharing(observer.getCurrentResult(), true), undefined)
  reads[1](Response.json({ detail: 'Portal unavailable.' }, { status: 503 }))
  // A retrying query would keep fetching with no error here.
  await until(() => observer.getCurrentResult().error !== null)
  const failed = observer.getCurrentResult()
  assert.equal(failed.fetchStatus, 'idle')
  assert.match(String(failed.error), /Portal unavailable/)
  // The cache still holds the earlier report, but a failed read never displays it.
  assert.deepEqual(failed.data, { ...report, title: null })
  assert.equal(settledItemSharing(failed, true), undefined)

  onlineManager.setOnline(true)
  focusManager.setFocused(true)
  // Longer than query-core's first browser retry delay (one second).
  await new Promise<void>((resolve) => setTimeout(resolve, 1_200))
  assert.equal(reads.length, 2, 'no automatic retry, reconnect or focus read')
  assert.ok(!statuses.includes('paused'))
})

test('control: the default online network mode pauses offline and resumes on reconnect', async (t) => {
  // Shows the harness observes reconnect replay, so the zero-read assertion above is meaningful.
  const { client, reads, subscriptions } = harness(t)
  onlineManager.setOnline(false)
  const observer = new QueryObserver(client, {
    ...itemSharingQuery('ctx', ID, true),
    networkMode: 'online',
  })
  subscriptions.push(observer.subscribe(() => undefined))
  await turns()
  assert.equal(observer.getCurrentResult().fetchStatus, 'paused')
  assert.equal(reads.length, 0)
  onlineManager.setOnline(true)
  // Resumed even though refetchOnReconnect is false.
  await until(() => reads.length === 1)
})
