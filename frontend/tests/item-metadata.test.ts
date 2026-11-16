import assert from 'node:assert/strict'
import { test } from 'node:test'
import { contentApi } from '../src/api/content.ts'
import { metadataChecks } from '../src/api/item-metadata.ts'

const ID = 'a'.repeat(32)
const fields = ['title', 'tags', 'summary', 'description', 'thumbnail', 'credits', 'terms']
const checks = fields.map((field, i) => ({
  field,
  state: i === 2 ? 'unknown' : i === 4 ? 'missing' : 'provided',
}))

function browserWindow(t: { after: (fn: () => void) => void }) {
  const previous = Object.getOwnPropertyDescriptor(globalThis, 'window')
  Object.defineProperty(globalThis, 'window', { configurable: true, value: new EventTarget() })
  t.after(() =>
    previous
      ? Object.defineProperty(globalThis, 'window', previous)
      : Reflect.deleteProperty(globalThis, 'window'),
  )
}

test('metadata projection distinguishes missing and unknown, with no raw extra values', () => {
  assert.deepEqual(
    metadataChecks([...checks].reverse().map((c) => ({ ...c, raw: 'private-metadata' }))),
    checks,
  )
  assert.equal(metadataChecks(undefined), null)
  assert.equal(metadataChecks(null), null)
  for (const bad of [
    {},
    [],
    checks.slice(1),
    [...checks, checks[0]],
    checks.map((c, i) => (i === 1 ? checks[0] : c)),
    checks.map((c, i) => (i === 2 ? { ...c, state: 'passed' } : c)),
    checks.map((c, i) => (i === 2 ? { ...c, field: '__proto__' } : c)),
    checks.map((c, i) => (i === 2 ? null : c)),
  ])
    assert.throws(() => metadataChecks(bad), /metadata review could not be verified/)
})

test('actual item detail GET projects metadata without another request and supports old results', async (t) => {
  browserWindow(t)
  const controller = new AbortController()
  const signal = controller.signal
  let sent: AbortSignal | null = null
  let body: unknown = { item: { id: ID }, metadata_checks: checks }
  const calls: string[] = []
  t.mock.method(globalThis, 'fetch', async (path: string, options: RequestInit) => {
    calls.push(path)
    sent = options.signal ?? null
    assert.ok(options.signal instanceof AbortSignal)
    assert.equal(options.body, undefined)
    return Response.json(body)
  })
  assert.deepEqual((await contentApi.detail(ID, signal)).metadata_checks, checks)
  body = { item: { id: ID } }
  assert.equal((await contentApi.detail(ID, signal)).metadata_checks, null)
  body = { item: { id: ID }, metadata_checks: [] }
  await assert.rejects(contentApi.detail(ID, signal), /metadata review could not be verified/)
  body = null
  await assert.rejects(contentApi.detail(ID, signal), /metadata review could not be verified/)
  assert.deepEqual(calls, Array(4).fill(`/api/content/${ID}`))
  // The fetch signal is the caller signal combined with a 15 s timeout, so
  // it is a distinct object that must still abort when the caller aborts.
  controller.abort()
  assert.equal(sent?.aborted, true)
})

test('cancelled and expired item reads cannot return metadata evidence', async (t) => {
  browserWindow(t)
  const controller = new AbortController()
  let release!: (response: Response) => void
  t.mock.method(
    globalThis,
    'fetch',
    async () =>
      new Promise<Response>((resolve) => {
        release = resolve
      }),
  )
  const read = contentApi.detail(ID, controller.signal)
  controller.abort()
  release(Response.json({ metadata_checks: checks }))
  await assert.rejects(read, { name: 'AbortError' })
  let expired = 0
  window.addEventListener('console-session-expired', () => {
    expired++
  })
  t.mock.method(globalThis, 'fetch', async () =>
    Response.json({ detail: 'Sign in again.' }, { status: 401 }),
  )
  await assert.rejects(contentApi.detail(ID, new AbortController().signal), /Sign in again/)
  assert.equal(expired, 1)
})
