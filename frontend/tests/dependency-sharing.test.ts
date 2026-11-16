import assert from 'node:assert/strict'
import { test } from 'node:test'
import { contentApi } from '../src/api/content.ts'
import type { DependencyReport } from '../src/api/content-types.ts'
import { dependencySharingChecks } from '../src/api/dependency-sharing.ts'

const A = 'a'.repeat(32),
  B = 'b'.repeat(32)
const row = { source: A, target: B, state: 'review', reason: 'public_audience_gap' }
const graph = {
  nodes: [{ key: A }, { key: B }],
  edges: [
    { source: A, target: B, path: '$.webmap' },
    { source: A, target: B, path: '$.other' },
  ],
  sharing_checks: [row],
} as unknown as DependencyReport

function browserWindow(t: { after: (fn: () => void) => void }) {
  const previous = Object.getOwnPropertyDescriptor(globalThis, 'window')
  Object.defineProperty(globalThis, 'window', { configurable: true, value: new EventTarget() })
  t.after(() =>
    previous
      ? Object.defineProperty(globalThis, 'window', previous)
      : Reflect.deleteProperty(globalThis, 'window'),
  )
}

test('sharing projection covers every unique link, rejects contradictory/partial rows and withholds extra data', () => {
  assert.deepEqual(
    dependencySharingChecks({
      ...graph,
      sharing_checks: [{ ...row, raw: 'secret' }],
    } as unknown as DependencyReport),
    [row],
  )
  assert.equal(dependencySharingChecks({ ...graph, sharing_checks: undefined }), null)
  assert.equal(dependencySharingChecks({ ...graph, sharing_checks: null }), null)
  assert.deepEqual(dependencySharingChecks({ ...graph, edges: [], sharing_checks: [] }), [])
  for (const checks of [
    [],
    [row, row],
    [{ ...row, state: 'compatible' }],
    [{ ...row, reason: '__proto__' }],
    [{ ...row, target: 'c'.repeat(32) }],
    [null],
    {},
  ])
    assert.throws(
      () => dependencySharingChecks({ ...graph, sharing_checks: checks } as DependencyReport),
      /could not be verified/,
    )
  assert.throws(
    () => dependencySharingChecks({ ...graph, nodes: [graph.nodes[0]] }),
    /could not be verified/,
  )
  assert.throws(
    () => dependencySharingChecks({ ...graph, edges: Array(81).fill(graph.edges[0]) }),
    /could not be verified/,
  )
})

test('actual dependency API preserves cancellation, old responses and one read without new endpoints', async (t) => {
  browserWindow(t)
  let body: unknown = graph
  const calls: string[] = []
  const controller = new AbortController()
  t.mock.method(globalThis, 'fetch', async (path: string, options: RequestInit) => {
    calls.push(path)
    assert.ok(options.signal instanceof AbortSignal)
    return Response.json(body)
  })
  assert.deepEqual((await contentApi.dependencies(A, controller.signal)).sharing_checks, [row])
  body = { nodes: graph.nodes, edges: graph.edges }
  assert.equal((await contentApi.dependencies(A, controller.signal)).sharing_checks, null)
  body = { ...graph, sharing_checks: [] }
  await assert.rejects(contentApi.dependencies(A, controller.signal), /could not be verified/)
  body = null
  await assert.rejects(contentApi.dependencies(A, controller.signal), /could not be verified/)
  assert.deepEqual(calls, Array(4).fill(`/api/dependencies/${A}`))
  t.mock.method(globalThis, 'fetch', async () => {
    controller.abort()
    return Response.json(graph)
  })
  await assert.rejects(contentApi.dependencies(A, controller.signal), { name: 'AbortError' })
})
