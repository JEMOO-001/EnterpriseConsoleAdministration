import assert from 'node:assert/strict'
import { test } from 'node:test'
import { operationsApi } from '../src/api/operations.ts'

const session = {
  state: 'authenticated',
  context_id: 'account-a-context',
  csrf_token: 'synthetic-csrf',
}

test('collector actions stop when the session read resolves for another account', async (t) => {
  const actions = [
    ['run', () => operationsApi.runHealth(session.context_id)],
    ['cancel', () => operationsApi.cancelJob(session.context_id, 'synthetic-job')],
    ['retry', () => operationsApi.retryJob(session.context_id, 'synthetic-job')],
    ['create schedule', () => operationsApi.createSchedule(session.context_id, 300, false)],
    [
      'update schedule',
      () =>
        operationsApi.updateSchedule(session.context_id, 'synthetic-schedule', { enabled: true }),
    ],
  ] as const
  for (const [name, action] of actions) {
    await t.test(name, async (variant) => {
      const requests: string[] = []
      variant.mock.method(globalThis, 'fetch', async (path: string) => {
        requests.push(path)
        await Promise.resolve()
        return Response.json({ ...session, context_id: 'account-b-context' })
      })
      await assert.rejects(action(), /account changed/)
      assert.deepEqual(requests, ['/api/auth/session'])
    })
  }
})

test('a same-account collector queues one run with the verified CSRF token', async (t) => {
  const events: string[] = []
  const previousWindow = Object.getOwnPropertyDescriptor(globalThis, 'window')
  Object.defineProperty(globalThis, 'window', {
    configurable: true,
    value: { dispatchEvent: (event: Event) => events.push(event.type) },
  })
  t.after(() => {
    if (previousWindow) Object.defineProperty(globalThis, 'window', previousWindow)
    else Reflect.deleteProperty(globalThis, 'window')
  })
  const writes: Array<{ path: string; options: RequestInit }> = []
  const queued = { id: 'synthetic-job', status: 'pending' }
  t.mock.method(globalThis, 'fetch', async (path: string, options: RequestInit) => {
    if (path === '/api/auth/session') return Response.json(session)
    writes.push({ path, options })
    return Response.json(queued)
  })
  assert.deepEqual(await operationsApi.runHealth(session.context_id), queued)
  assert.equal(writes.length, 1)
  assert.equal(writes[0].path, '/api/jobs')
  assert.equal(writes[0].options.method, 'POST')
  assert.equal(writes[0].options.credentials, 'same-origin')
  assert.equal(new Headers(writes[0].options.headers).get('X-CSRF-Token'), session.csrf_token)
  assert.deepEqual(JSON.parse(String(writes[0].options.body)), { kind: 'portal_health' })
  assert.deepEqual(events, ['console-content-read'])
})
