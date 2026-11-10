import assert from 'node:assert/strict'
import { test } from 'node:test'
import { alertsApi, maintenanceApi } from '../src/api/alerts.ts'
import type {
  AlertsStatus,
  MaintenancePreview,
  MaintenanceResult,
  Preview,
} from '../src/api/alerts.ts'
import {
  parseMaintenancePreview,
  parseMaintenanceResult,
  parseMaintenanceState,
} from '../src/api/alert-maintenance-contract.ts'
import { AlertsController } from '../src/features/alerts/alerts-controller.ts'
import { ConsoleReadError } from '../src/api/session-read.ts'

const stamp = '2026-10-24T01:00:00Z'
const identifier = 'a'.repeat(32)
const anchor = 'f'.repeat(32)
const choice = {
  action: 'schedule' as const,
  starts_at: '2026-10-24T01:01:00Z',
  ends_at: '2026-10-24T01:02:00Z',
  reason: 'planned_work' as const,
}
const preview: MaintenancePreview = {
  id: identifier,
  probe: 'portal',
  revision: 0,
  maintenance_revision: 0,
  action: 'schedule',
  created_at: stamp,
  expires_at: choice.ends_at,
  window: {
    id: identifier,
    starts_at: choice.starts_at,
    ends_at: choice.ends_at,
    reason: choice.reason,
    cancelled_at: null,
  },
  state: 'preview',
  result: null,
}
const result: MaintenanceResult = {
  id: identifier,
  probe: 'portal',
  revision: 0,
  maintenance_revision: 1,
  action: 'schedule',
  changed_at: '2026-10-24T01:00:01Z',
  window: preview.window,
}
const status: AlertsStatus = {
  checked_at: stamp,
  latest_job_id: null,
  rules: ['portal', 'sharing'].map((probe) => ({
    probe: probe as 'portal' | 'sharing',
    revision: 0,
    retained_evaluations: 0,
    archived_evaluations: 0,
    active_alert: null,
    active_since: null,
    active_evidence: null,
    last_evaluation: null,
    maintenance: { revision: 0, scheduled_windows: 0, changed_at: null, window: null },
  })),
}
function normal(): typeof alertsApi {
  return {
    ...alertsApi,
    status: async () => structuredClone(status),
    history: async () => ({ view: 'recent', events: [], next_start: -1, checked_at: stamp }),
    preview: async () => {
      throw new Error('unexpected evaluation preview')
    },
  }
}
function adapter(): typeof maintenanceApi {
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
test('maintenance projection keeps bounded UTC window and exact result while dropping unrelated fields', () => {
  assert.deepEqual(parseMaintenancePreview({ ...preview, secret: 'drop' }), preview)
  assert.deepEqual(parseMaintenanceResult({ ...result, secret: 'drop' }), result)
  assert.throws(() =>
    parseMaintenanceState({
      revision: 201,
      scheduled_windows: 100,
      changed_at: stamp,
      window: preview.window,
    }),
  )
  for (const invalid of [
    { ...preview, window: { ...preview.window, starts_at: '2026-02-30T01:01:00Z' } },
    { ...preview, window: { ...preview.window, starts_at: '2026-10-24T01:01:00' } },
    { ...preview, window: { ...preview.window, ends_at: choice.starts_at } },
    { ...preview, maintenance_revision: '0' },
    { ...preview, state: ['preview'] },
    { ...preview, window: { ...preview.window, cancelled_at: stamp } },
    { ...preview, state: 'applied', result: { ...result, maintenance_revision: 2 } },
    { ...preview, state: 'applied', result: { ...result, changed_at: choice.ends_at } },
  ])
    assert.throws(() => parseMaintenancePreview(invalid))
})
test('lost maintenance apply locks every competing action until exact receipt or durable audit resolution', async () => {
  const api = adapter()
  let writes = 0
  api.apply = async () => {
    writes++
    throw new Error('lost')
  }
  api.receipt = async () => ({ ...preview, state: 'expired' })
  const controller = new AlertsController('account-a', normal(), undefined, api)
  await controller.load()
  await controller.previewMaintenance('portal', choice)
  assert.equal(writes, 0)
  await controller.applyMaintenance()
  await controller.applyMaintenance()
  controller.discard()
  await controller.previewArchive('portal')
  await controller.preview('portal')
  assert.equal(writes, 1)
  await controller.maintenanceReceipt()
  assert.equal(controller.snapshot().uncertain, true)
  api.record = async () => ({ ...result, window: { ...result.window, reason: 'upgrade' } })
  await controller.maintenanceRecord()
  assert.equal(controller.snapshot().uncertain, true)
  api.record = async () => result
  await controller.maintenanceRecord()
  assert.equal(controller.snapshot().uncertain, false)
  assert.equal(controller.snapshot().maintenance?.state, 'applied')
  assert.equal(controller.snapshot().status, null)
  await controller.applyMaintenance()
  assert.equal(writes, 1)
})
test('mismatched maintenance selection and terminal receipt regression cannot authorize a write', async () => {
  const api = adapter()
  const controller = new AlertsController('account-a', normal(), undefined, api)
  await controller.load()
  api.preview = async () => ({ ...preview, window: { ...preview.window, reason: 'upgrade' } })
  await controller.previewMaintenance('portal', choice)
  assert.equal(controller.snapshot().maintenance, null)
  api.preview = async () => preview
  await controller.previewMaintenance('portal', choice)
  await controller.applyMaintenance()
  api.receipt = async () => preview
  await controller.maintenanceReceipt()
  assert.equal(controller.snapshot().maintenance?.state, 'applied')
  assert.equal(controller.snapshot().uncertain, false)
})
test('the last cancellation binds revision200 and the existing window without another schedule or replay', async () => {
  const api = adapter()
  const base = normal()
  base.status = async () => ({
    ...status,
    rules: status.rules.map((rule) => ({
      ...rule,
      maintenance: {
        revision: 199,
        scheduled_windows: 100,
        changed_at: stamp,
        window: preview.window,
      },
    })),
  })
  const cancellation: MaintenancePreview = {
    ...preview,
    id: 'b'.repeat(32),
    maintenance_revision: 199,
    action: 'cancel',
  }
  const committed: MaintenanceResult = {
    ...result,
    id: cancellation.id,
    maintenance_revision: 200,
    action: 'cancel',
    window: { ...preview.window, cancelled_at: result.changed_at },
  }
  api.preview = async () => parseMaintenancePreview(cancellation)
  let writes = 0
  api.apply = async () => {
    writes++
    return parseMaintenanceResult(committed)
  }
  const controller = new AlertsController('account-a', base, undefined, api)
  await controller.load()
  await controller.previewMaintenance('portal', { action: 'cancel', window_id: preview.window.id })
  assert.equal(writes, 0)
  await controller.applyMaintenance()
  await controller.applyMaintenance()
  assert.equal(writes, 1)
  assert.equal(controller.snapshot().maintenance?.result?.maintenance_revision, 200)
  assert.equal(controller.snapshot().maintenance?.result?.window.cancelled_at, result.changed_at)
  assert.throws(() => parseMaintenanceResult({ ...committed, window: preview.window }))
})

test('status refresh clears unused maintenance consent but receipt404 never unlocks an unknown result', async () => {
  const api = adapter()
  let writes = 0
  api.apply = async () => {
    writes++
    throw new Error('lost')
  }
  api.receipt = async () => {
    throw new ConsoleReadError(404, 'Unavailable')
  }
  const controller = new AlertsController('account-a', normal(), undefined, api)
  await controller.load()
  await controller.previewMaintenance('portal', choice)
  await controller.load()
  await controller.applyMaintenance()
  assert.equal(writes, 0)
  await controller.previewMaintenance('portal', choice)
  await controller.applyMaintenance()
  await controller.load()
  await controller.maintenanceReceipt()
  controller.discard()
  assert.equal(controller.snapshot().maintenance?.id, identifier)
  assert.equal(controller.snapshot().uncertain, true)
})
test('disposal revokes a pending maintenance read and late private reply cannot restore it', async () => {
  const api = adapter()
  let finish!: (value: MaintenancePreview) => void
  let held: AbortSignal | undefined
  let requests = 0
  api.preview = async (_context, _probe, _revision, _maintenanceRevision, _choice, signal) => {
    requests++
    held = signal
    return new Promise((resolve) => {
      finish = resolve
    })
  }
  const controller = new AlertsController('account-a', normal(), undefined, api)
  await controller.load()
  const pending = controller.previewMaintenance('portal', choice)
  await controller.previewMaintenance('portal', choice)
  assert.equal(requests, 1)
  controller.dispose()
  assert.equal(held?.aborted, true)
  finish(preview)
  await pending
  assert.equal(controller.snapshot().maintenance, null)
})
test('evaluation preview refuses another configuration revision and wrong suppression cannot replace its result', async () => {
  const api = normal()
  api.status = async () => ({ ...status, latest_job_id: anchor })
  const evaluation: Preview = {
    id: 'b'.repeat(32),
    probe: 'portal',
    revision: 0,
    created_at: stamp,
    expires_at: choice.ends_at,
    proposed: 'opened',
    state: 'preview',
    result: null,
    maintenance_revision: 1,
    maintenance_window_id: identifier,
    suppressed: true,
    evidence: { anchor_id: anchor, decision: 'down', observations: [] },
  }
  api.preview = async () => evaluation
  const controller = new AlertsController('account-a', api)
  await controller.load()
  await controller.preview('portal')
  assert.equal(controller.snapshot().preview, null)
  api.status = async () => ({
    ...status,
    latest_job_id: anchor,
    rules: status.rules.map((rule) => ({
      ...rule,
      maintenance: { revision: 1, scheduled_windows: 1, changed_at: stamp, window: preview.window },
    })),
  })
  await controller.load()
  await controller.preview('portal')
  api.apply = async () => ({
    id: 'c'.repeat(32),
    probe: 'portal',
    revision: 1,
    evaluated_at: stamp,
    evidence: evaluation.evidence,
    outcome: 'opened',
    inbox: true,
    active_alert: 'c'.repeat(32),
    active_since: stamp,
    alert_id: 'c'.repeat(32),
    suppressed: false,
    maintenance_window_id: null,
  })
  await controller.apply()
  assert.equal(controller.snapshot().uncertain, true)
  assert.equal(controller.snapshot().preview?.result, null)
})
test('actual maintenance API binds account CSRF fixed routes closed selection and refuses incoherent notification fields', async (t) => {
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
    if (path.endsWith('/maintenance/preview')) return Response.json(preview)
    if (path.endsWith('/maintenance/apply')) return Response.json(result)
    return Response.json({
      view: 'recent',
      events: [
        {
          id: identifier,
          outcome: 'opened',
          inbox: true,
          suppressed: true,
          maintenance_window_id: identifier,
        },
      ],
      next_start: -1,
      checked_at: stamp,
    })
  })
  const signal = new AbortController().signal
  await assert.rejects(
    maintenanceApi.preview('other', 'portal', 0, 0, choice, signal),
    /account changed/,
  )
  calls.length = 0
  await maintenanceApi.preview('account-a', 'portal', 0, 0, choice, signal)
  await maintenanceApi.apply('account-a', identifier, signal)
  assert.deepEqual(
    calls.map((call) => call.path),
    [
      '/api/auth/session',
      '/api/alerts/maintenance/preview',
      '/api/auth/session',
      '/api/alerts/maintenance/apply',
    ],
  )
  assert.equal(new Headers(calls[1].options?.headers).get('X-CSRF-Token'), 'synthetic')
  assert.deepEqual(JSON.parse(String(calls[1].options?.body)), {
    probe: 'portal',
    revision: 0,
    maintenance_revision: 0,
    ...choice,
  })
  assert.deepEqual(JSON.parse(String(calls[3].options?.body)), {
    preview_id: identifier,
    confirm: true,
  })
  await assert.rejects(alertsApi.history(0, signal), /bounded private record/)
})
