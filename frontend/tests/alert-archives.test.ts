import assert from 'node:assert/strict'
import { test } from 'node:test'
import {
  alertArchiveApi,
  alertsApi,
  canPreviewRule,
  ALERT_REVISION_LIMIT,
} from '../src/api/alerts.ts'
import type { ArchivePreview, ArchiveResult, AlertsStatus, Evaluation } from '../src/api/alerts.ts'
import { parseArchivePreview, parseArchiveResult } from '../src/api/alert-archive-contract.ts'
import { AlertsController } from '../src/features/alerts/alerts-controller.ts'
import { ConsoleReadError } from '../src/api/session-read.ts'

const stamp = '2026-10-24T01:00:00Z'
const ticket = 'a'.repeat(32)
const opening = 'd'.repeat(32)
const latestId = 'e'.repeat(32)
const anchor = 'f'.repeat(32)
const ids = ['b'.repeat(32), 'c'.repeat(32)]
const facts = {
  anchor_id: anchor,
  decision: 'down' as const,
  observations: [0, 1, 2].map((number) => ({
    job_id: (number + 1).toString().repeat(32),
    trace_id: (number + 4).toString().repeat(32),
    state: 'down' as const,
    observed_at: new Date(Date.parse(stamp) - 5000 - number * 30_000).toISOString(),
    finished_at: new Date(Date.parse(stamp) - 4000 - number * 30_000).toISOString(),
  })),
}
const latest: Evaluation = {
  id: latestId,
  probe: 'portal',
  revision: 4,
  evaluated_at: stamp,
  evidence: facts,
  outcome: 'unchanged',
  inbox: false,
  alert_id: opening,
  active_alert: opening,
  active_since: '2026-10-24T00:50:00Z',
}
const status: AlertsStatus = {
  checked_at: stamp,
  latest_job_id: anchor,
  rules: [
    {
      probe: 'portal',
      revision: 4,
      retained_evaluations: 4,
      archived_evaluations: 0,
      active_alert: opening,
      active_since: latest.active_since,
      active_evidence: facts,
      last_evaluation: latest,
    },
    {
      probe: 'sharing',
      revision: 0,
      retained_evaluations: 0,
      archived_evaluations: 0,
      active_alert: null,
      active_since: null,
      active_evidence: null,
      last_evaluation: null,
    },
  ],
}
const preview: ArchivePreview = {
  id: ticket,
  probe: 'portal',
  revision: 4,
  created_at: stamp,
  expires_at: '2026-10-24T01:02:00Z',
  event_ids: ids,
  retained_evaluations: 4,
  archived_evaluations: 0,
  active_alert: opening,
  latest_event_id: latestId,
  state: 'preview',
  result: null,
}
const result: ArchiveResult = {
  id: ticket,
  probe: 'portal',
  revision: 5,
  archived_at: '2026-10-24T01:00:01Z',
  event_ids: ids,
  moved_count: 2,
  retained_evaluations: 2,
  archived_evaluations: 2,
}
function ordinary(): typeof alertsApi {
  return {
    status: async () => status,
    history: async (_start, _signal, view = 'recent') => ({
      view,
      events: [],
      next_start: -1,
      checked_at: stamp,
    }),
    inspection: async () => ({
      status,
      history: { events: [], next_start: -1, checked_at: stamp },
    }),
    preview: async () => {
      throw new Error('unexpected evaluation preview')
    },
    apply: async () => {
      throw new Error('unexpected evaluation write')
    },
    receipt: async () => {
      throw new Error('unexpected evaluation receipt')
    },
  }
}
function archive(): typeof alertArchiveApi {
  return {
    preview: async () => structuredClone(preview),
    apply: async () => structuredClone(result),
    receipt: async () => ({
      ...structuredClone(preview),
      state: 'applied',
      result: structuredClone(result),
    }),
    record: async () => structuredClone(result),
  }
}

test('archive projection bounds selected IDs counts UTC dates protected records and terminal results', () => {
  assert.deepEqual(parseArchivePreview({ ...preview, secret: 'drop' }), preview)
  assert.deepEqual(parseArchiveResult({ ...result, secret: 'drop' }), result)
  for (const bad of [
    { ...preview, event_ids: [ids[0], ids[0]] },
    { ...preview, event_ids: [opening] },
    { ...preview, event_ids: [latestId] },
    { ...preview, retained_evaluations: 2 },
    { ...preview, archived_evaluations: 999 },
    { ...preview, state: ['preview'] },
    { ...preview, created_at: '2026-02-30T01:00:00Z' },
    { ...preview, created_at: '2026-10-24T01:00:00' },
    { ...preview, state: 'applied', result: { ...result, retained_evaluations: 3 } },
    { ...preview, state: 'preview', result },
    { ...preview, state: 'applied', result: { ...result, archived_at: preview.expires_at } },
  ])
    assert.throws(() => parseArchivePreview(bad))
  assert.throws(() => parseArchiveResult({ ...result, moved_count: 1 }))
})

test('archive consent action dispatches once and a lost reply stays locked until an exact durable record', async () => {
  let writes = 0
  const adapter = archive()
  adapter.apply = async () => {
    writes++
    throw new Error('lost')
  }
  adapter.receipt = async () => ({ ...preview, state: 'expired' })
  const controller = new AlertsController('account-a', ordinary(), adapter)
  await controller.load()
  await controller.previewArchive('portal')
  assert.equal(writes, 0)
  await controller.applyArchive()
  await controller.applyArchive()
  controller.discard()
  await controller.preview('portal')
  assert.equal(writes, 1)
  assert.equal(controller.snapshot().uncertain, true)
  await controller.archiveReceipt()
  assert.equal(controller.snapshot().uncertain, true)
  adapter.record = async () => ({ ...result, event_ids: [ids[0]] })
  await controller.archiveRecord()
  assert.equal(controller.snapshot().uncertain, true)
  adapter.record = async () => result
  await controller.archiveRecord()
  assert.equal(controller.snapshot().uncertain, false)
  assert.equal(controller.snapshot().archive?.result?.revision, 5)
  assert.equal(controller.snapshot().status, null)
  await controller.applyArchive()
  assert.equal(writes, 1)
})

test('archive mismatched apply or receipt cannot replace the bound ticket or restore consumed consent', async () => {
  const adapter = archive()
  adapter.apply = async () => ({ ...result, revision: 6 })
  const controller = new AlertsController('account-a', ordinary(), adapter)
  await controller.load()
  await controller.previewArchive('portal')
  await controller.applyArchive()
  assert.equal(controller.snapshot().uncertain, true)
  adapter.receipt = async () => ({ ...preview, id: latestId, state: 'applied', result })
  await controller.archiveReceipt()
  assert.equal(controller.snapshot().uncertain, true)
  assert.equal(controller.snapshot().archive?.id, ticket)
  adapter.receipt = async () => ({ ...preview, state: 'applied', result })
  await controller.archiveReceipt()
  adapter.receipt = async () => preview
  await controller.archiveReceipt()
  assert.equal(controller.snapshot().archive?.state, 'applied')
  assert.equal(controller.snapshot().uncertain, false)
})

test('new status invalidates an unused archive; failed receipt404 never resolves an unknown archive', async () => {
  const adapter = archive()
  let writes = 0
  adapter.apply = async () => {
    writes++
    throw new Error('lost')
  }
  adapter.receipt = async () => {
    throw new ConsoleReadError(404, 'Unavailable')
  }
  const controller = new AlertsController('account-a', ordinary(), adapter)
  await controller.load()
  await controller.previewArchive('portal')
  await controller.load()
  await controller.applyArchive()
  assert.equal(writes, 0)
  await controller.previewArchive('portal')
  await controller.applyArchive()
  await controller.load()
  await controller.archiveReceipt()
  controller.discard()
  assert.equal(controller.snapshot().uncertain, true)
  assert.equal(controller.snapshot().archive?.id, ticket)
  controller.dispose()
  assert.equal(controller.snapshot().archive, null)
})

test('history views bind actual selection and failed replacement withholds prior records', async () => {
  assert.equal(canPreviewRule({ ...status.rules[0], retained_evaluations: -1 }), false)
  assert.equal(canPreviewRule({ ...status.rules[0], archived_evaluations: 1001 }), false)
  const adapter = ordinary()
  const controller = new AlertsController('account-a', adapter)
  await controller.load()
  await controller.page(0, 'archived')
  assert.equal(controller.snapshot().historyView, 'archived')
  adapter.history = async () => ({ view: 'recent', events: [], next_start: -1, checked_at: stamp })
  await controller.page(20, 'archived')
  assert.equal(controller.snapshot().history, null)
  assert.match(controller.snapshot().error!, /does not match/)
  assert.equal(
    canPreviewRule({
      ...status.rules[0],
      revision: 1111,
      retained_evaluations: 2,
      archived_evaluations: 998,
    }),
    true,
  )
  assert.equal(
    canPreviewRule({
      ...status.rules[0],
      revision: 1111,
      retained_evaluations: 100,
      archived_evaluations: 1000,
    }),
    true,
  )
  assert.equal(
    canPreviewRule({ ...status.rules[0], revision: ALERT_REVISION_LIMIT, retained_evaluations: 2 }),
    false,
  )
})

test('pending archive preview disposal aborts and withholds late private records', async () => {
  let finish!: (value: ArchivePreview) => void
  let held: AbortSignal | undefined
  let calls = 0
  const adapter = archive()
  adapter.preview = async (_context, _probe, _revision, signal) => {
    held = signal
    calls++
    return new Promise((resolve) => {
      finish = resolve
    })
  }
  const controller = new AlertsController('account-a', ordinary(), adapter)
  await controller.load()
  const pending = controller.previewArchive('portal')
  await controller.previewArchive('portal')
  assert.equal(calls, 1)
  controller.dispose()
  assert.equal(held?.aborted, true)
  finish(preview)
  await pending
  assert.equal(controller.snapshot().archive, null)
  assert.equal(controller.snapshot().status, null)
})

test('archive API uses only fixed same-account CSRF routes and archived history has an explicit bounded selector', async (t) => {
  const previous = Object.getOwnPropertyDescriptor(globalThis, 'window')
  Object.defineProperty(globalThis, 'window', {
    configurable: true,
    value: { dispatchEvent: () => true },
  })
  t.after(() =>
    previous
      ? Object.defineProperty(globalThis, 'window', previous)
      : Reflect.deleteProperty(globalThis, 'window'),
  )
  const calls: { path: string; options?: RequestInit }[] = []
  t.mock.method(globalThis, 'fetch', async (path: string, options?: RequestInit) => {
    calls.push({ path, options })
    if (path === '/api/auth/session')
      return Response.json({
        state: 'authenticated',
        context_id: 'account-a',
        csrf_token: 'synthetic',
      })
    if (path === '/api/alerts/archive/preview') return Response.json(preview)
    if (path === '/api/alerts/archive/apply') return Response.json(result)
    return Response.json({ view: 'archived', events: [], next_start: -1, checked_at: stamp })
  })
  const signal = new AbortController().signal
  await assert.rejects(alertArchiveApi.preview('other', 'portal', 4, signal), /account changed/)
  calls.length = 0
  await alertArchiveApi.preview('account-a', 'portal', 4, signal)
  await alertArchiveApi.apply('account-a', ticket, signal)
  assert.deepEqual(
    calls.map((call) => call.path),
    [
      '/api/auth/session',
      '/api/alerts/archive/preview',
      '/api/auth/session',
      '/api/alerts/archive/apply',
    ],
  )
  assert.equal(new Headers(calls[1].options?.headers).get('X-CSRF-Token'), 'synthetic')
  assert.deepEqual(JSON.parse(String(calls[1].options?.body)), { probe: 'portal', revision: 4 })
  assert.deepEqual(JSON.parse(String(calls[3].options?.body)), {
    preview_id: ticket,
    confirm: true,
  })
  calls.length = 0
  await alertsApi.history(1980, signal, 'archived')
  assert.equal(calls[0].path, '/api/alerts/history?start=1980&view=archived')
  assert.throws(() => alertsApi.history(220, signal, 'recent'))
  assert.throws(() => alertsApi.history(2020, signal, 'archived'))
})
