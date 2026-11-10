import assert from 'node:assert/strict'
import { test } from 'node:test'
import { incidentsApi } from '../src/api/incidents.ts'
import type {
  IncidentChoice,
  IncidentDetail,
  IncidentMember,
  IncidentPreview,
  IncidentRecord,
} from '../src/api/incidents.ts'
import {
  incidentDetail,
  incidentOpenings,
  incidentPreview,
  incidentRecord,
  normalizeChoice,
} from '../src/api/incident-contract.ts'
import { IncidentsController } from '../src/features/incidents/incidents-controller.ts'
import { ConsoleReadError } from '../src/api/session-read.ts'

const stamp = '2026-10-24T01:00:00Z'
const identifier = 'a'.repeat(32)
const openingId = 'b'.repeat(32)
const member: IncidentMember = {
  id: openingId,
  verified_opening: true,
  probe: 'portal',
  opened_at: stamp,
  anchor_id: 'c'.repeat(32),
  current_state: 'active',
  policy_revision: 1,
}
const choice: IncidentChoice = {
  action: 'create',
  revision: 0,
  title: 'Operator investigation',
  member_ids: [openingId],
}
const preview: IncidentPreview = {
  id: identifier,
  incident_id: identifier,
  revision: 0,
  action: 'create',
  proposed_status: 'open',
  title: choice.title,
  note: null,
  members: [member],
  created_at: stamp,
  expires_at: '2026-10-24T01:02:00Z',
  state: 'preview',
  result: null,
}
const result: IncidentRecord = {
  id: identifier,
  incident_id: identifier,
  revision: 1,
  action: 'create',
  status: 'open',
  changed_at: '2026-10-24T01:00:01Z',
  title: preview.title,
  note: null,
  members: [member],
}
const detail: IncidentDetail = {
  incident: {
    id: identifier,
    title: preview.title,
    revision: 1,
    status: 'open',
    member_count: 1,
    created_at: result.changed_at,
    updated_at: result.changed_at,
  },
  members: [member],
  events: [result],
  next_start: -1,
  checked_at: '2026-10-24T01:00:02Z',
}
function adapter(): typeof incidentsApi {
  return {
    list: async () => ({ incidents: [], next_start: -1, checked_at: stamp }),
    openings: async () => ({
      members: [member],
      limited: false,
      next_start: -1,
      checked_at: stamp,
    }),
    detail: async () => detail,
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

test('incident projection binds owned opening shape, plain assertions, timeline and reserved operator resolution', () => {
  assert.deepEqual(incidentPreview({ ...preview, raw_native_secret: 'drop' }), preview)
  assert.deepEqual(incidentRecord({ ...result, raw_native_secret: 'drop' }), result)
  assert.deepEqual(incidentDetail(detail, identifier, 0), detail)
  for (const bad of [
    { ...preview, members: [{ ...member, verified_opening: false }] },
    { ...preview, members: [member, member] },
    { ...preview, title: 'hidden\u202econtrol' },
    { ...preview, created_at: '2026-02-30T01:00:00Z' },
    { ...preview, state: 'applied', result: { ...result, status: 'resolved' } },
    { ...preview, state: 'applied', result: { ...result, changed_at: preview.expires_at } },
  ])
    assert.throws(() => incidentPreview(bad))
  assert.throws(() =>
    incidentDetail(
      { ...detail, events: [{ ...result, members: [{ ...member, id: 'd'.repeat(32) }] }] },
      identifier,
      0,
    ),
  )
  assert.throws(() => normalizeChoice({ ...choice, member_ids: [openingId, openingId] }))
  assert.throws(() =>
    normalizeChoice({ action: 'note', incident_id: identifier, revision: 100, note: 'Reserved' }),
  )
  const closing: IncidentPreview = {
    ...preview,
    id: 'd'.repeat(32),
    revision: 100,
    action: 'resolve',
    proposed_status: 'resolved',
    note: 'Operator resolution only; alert remains active.',
  }
  const closed: IncidentRecord = {
    ...result,
    id: closing.id,
    revision: 101,
    action: 'resolve',
    status: 'resolved',
    note: closing.note,
  }
  assert.equal(
    incidentPreview({ ...closing, state: 'applied', result: closed }).result?.revision,
    101,
  )
  assert.equal(incidentRecord(closed).members[0].current_state, 'active')
  assert.deepEqual(
    incidentOpenings({ members: [], limited: true, next_start: 20, checked_at: stamp }, 0).members,
    [],
  )
})

test('incident preview never applies automatically and lost reply stays locked until an exact durable record', async () => {
  const api = adapter()
  let writes = 0
  api.apply = async () => {
    writes++
    throw new Error('lost')
  }
  api.receipt = async () => {
    throw new ConsoleReadError(404, 'Unavailable')
  }
  const controller = new IncidentsController('account-a', api)
  await controller.load()
  await controller.preview(choice)
  assert.equal(writes, 0)
  await controller.apply()
  await controller.apply()
  controller.discard()
  await controller.load()
  await controller.receipt()
  await controller.preview(choice)
  assert.equal(writes, 1)
  assert.equal(controller.snapshot().uncertain, true)
  api.record = async () => ({ ...result, members: [{ ...member, policy_revision: 2 }] })
  await controller.record()
  assert.equal(controller.snapshot().uncertain, true)
  api.record = async () => result
  await controller.record()
  assert.equal(controller.snapshot().uncertain, false)
  assert.equal(controller.snapshot().preview?.state, 'applied')
  assert.equal(controller.snapshot().list, null)
  await controller.apply()
  assert.equal(writes, 1)
})

test('nonterminal and regressed receipts cannot clear unknown outcome or restore consumed incident consent', async () => {
  const api = adapter()
  api.apply = async () => {
    throw new Error('lost')
  }
  api.receipt = async () => ({ ...preview, state: 'expired' })
  const controller = new IncidentsController('account-a', api)
  await controller.load()
  await controller.preview(choice)
  await controller.apply()
  await controller.receipt()
  assert.equal(controller.snapshot().uncertain, true)
  api.receipt = async () => ({ ...preview, state: 'applied', result })
  await controller.receipt()
  api.receipt = async () => preview
  await controller.receipt()
  assert.equal(controller.snapshot().preview?.state, 'applied')
  assert.equal(controller.snapshot().uncertain, false)
})

test('replacement reads revoke unused incident consent and withhold mismatched private detail', async () => {
  const api = adapter()
  let writes = 0
  api.apply = async () => {
    writes++
    return result
  }
  const controller = new IncidentsController('account-a', api)
  await controller.load()
  await controller.preview(choice)
  await controller.load()
  await controller.apply()
  assert.equal(writes, 0)
  api.preview = async () => ({ ...preview, title: 'Wrong unapproved title' })
  await controller.preview(choice)
  assert.equal(controller.snapshot().preview, null)
  await controller.select(identifier)
  api.detail = async () => ({ ...detail, incident: { ...detail.incident, id: 'e'.repeat(32) } })
  await controller.select(identifier)
  assert.equal(controller.snapshot().detail, null)
  assert.match(controller.snapshot().error!, /does not match/)
})

test('disposal aborts a pending incident request and ignores private late completion', async () => {
  const api = adapter()
  let finish!: (value: IncidentPreview) => void
  let held: AbortSignal | undefined
  let requests = 0
  api.preview = async (_context, _choice, signal) => {
    held = signal
    requests++
    return new Promise((resolve) => {
      finish = resolve
    })
  }
  const controller = new IncidentsController('account-a', api)
  await controller.load()
  const pending = controller.preview(choice)
  await controller.preview(choice)
  assert.equal(requests, 1)
  controller.dispose()
  assert.equal(held?.aborted, true)
  finish(preview)
  await pending
  assert.equal(controller.snapshot().preview, null)
  assert.equal(controller.snapshot().openings, null)
})

test('failed parallel incident reads revoke a late401 before it can expire a replacement account', async (t) => {
  const oldWindow = Object.getOwnPropertyDescriptor(globalThis, 'window')
  let notifications = 0
  Object.defineProperty(globalThis, 'window', {
    configurable: true,
    value: {
      dispatchEvent: () => {
        notifications++
        return true
      },
    },
  })
  t.after(() =>
    oldWindow
      ? Object.defineProperty(globalThis, 'window', oldWindow)
      : Reflect.deleteProperty(globalThis, 'window'),
  )
  let finish!: (value: Response) => void
  let held: AbortSignal | null | undefined
  t.mock.method(globalThis, 'fetch', async (_path: string, options?: RequestInit) => {
    held = options?.signal
    return new Promise<Response>((resolve) => {
      finish = resolve
    })
  })
  const api = adapter()
  api.list = async () => {
    throw new Error('list unavailable')
  }
  api.openings = incidentsApi.openings
  const controller = new IncidentsController('account-a', api)
  await controller.load()
  assert.equal(held?.aborted, true)
  controller.dispose()
  finish(Response.json({ detail: 'Expired' }, { status: 401 }))
  await new Promise((resolve) => setTimeout(resolve, 0))
  assert.equal(notifications, 0)
  assert.equal(controller.snapshot().openings, null)
})

test('actual incident API sends only fixed selectors with same-account CSRF and refuses bad DTO or page bounds', async (t) => {
  const oldWindow = Object.getOwnPropertyDescriptor(globalThis, 'window')
  Object.defineProperty(globalThis, 'window', {
    configurable: true,
    value: { dispatchEvent: () => true },
  })
  t.after(() =>
    oldWindow
      ? Object.defineProperty(globalThis, 'window', oldWindow)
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
    if (path === '/api/incidents/preview') return Response.json(preview)
    if (path === '/api/incidents/apply') return Response.json(result)
    return Response.json({ ...detail, incident: { ...detail.incident, id: openingId } })
  })
  const signal = new AbortController().signal
  await assert.rejects(incidentsApi.preview('other', choice, signal), /account changed/)
  calls.length = 0
  await incidentsApi.preview('account-a', choice, signal)
  await incidentsApi.apply('account-a', identifier, signal)
  assert.deepEqual(
    calls.map((call) => call.path),
    ['/api/auth/session', '/api/incidents/preview', '/api/auth/session', '/api/incidents/apply'],
  )
  assert.deepEqual(JSON.parse(String(calls[1].options?.body)), choice)
  assert.equal(new Headers(calls[1].options?.headers).get('X-CSRF-Token'), 'synthetic')
  assert.deepEqual(JSON.parse(String(calls[3].options?.body)), {
    preview_id: identifier,
    confirm: true,
  })
  calls.length = 0
  await assert.rejects(incidentsApi.list(120, signal))
  await assert.rejects(incidentsApi.openings(2220, signal))
  assert.equal(calls.length, 0)
  await assert.rejects(incidentsApi.detail(identifier, 0, signal), /bounded private record/)
  assert.equal(calls[0].path, '/api/incidents/' + identifier + '?start=0')
})
