import assert from 'node:assert/strict'
import { test } from 'node:test'
import { incidentPreview } from '../src/api/incident-contract.ts'
import { setImmediate } from 'node:timers/promises'
import {
  incidentRequest,
  incidentRequestPage,
  incidentRequestsApi,
} from '../src/api/incident-requests.ts'
import { IncidentRequestsController } from '../src/features/incidents/incident-requests-controller.ts'
import { IncidentsController } from '../src/features/incidents/incidents-controller.ts'
import { incidentsApi } from '../src/api/incidents.ts'
import { ConsoleReadError } from '../src/api/session-read.ts'
import { authApi } from '../src/api/auth.ts'

const stamp = '2026-10-25T00:00:00Z'
const member = {
  id: 'b'.repeat(32),
  verified_opening: true,
  probe: 'portal',
  opened_at: stamp,
  anchor_id: 'c'.repeat(32),
  current_state: 'active',
  policy_revision: 1,
}
const original = {
  id: 'a'.repeat(32),
  incident_id: 'a'.repeat(32),
  revision: 0,
  action: 'create',
  proposed_status: 'open',
  title: 'Operator investigation',
  note: null,
  members: [member],
  created_at: stamp,
  expires_at: '2026-10-25T00:02:00Z',
  state: 'preview',
  result: null,
}
test('incident original lifetime refuses one microsecond beyond its exact window', () => {
  assert.throws(
    () => incidentPreview({ ...original, expires_at: '2026-10-25T00:02:00.000001Z' }),
    /bounded private record/,
  )
})

const saved = {
  id: original.id,
  incident_id: original.incident_id,
  revision: 1,
  action: 'create',
  status: 'open',
  changed_at: '2026-10-25T00:00:01Z',
  title: original.title,
  note: null,
  members: original.members,
}
const unknown = incidentRequest({
  id: original.id,
  requested_at: stamp,
  proposal: original,
  outcome: null,
  limited: false,
})
const known = incidentRequest({ ...unknown, outcome: saved })
const page = {
  records: [unknown],
  start: 0,
  next_start: -1,
  limited: false,
  checked_at: '2026-10-25T00:00:02Z',
}

test('incident requests bind full target action note member evidence and exact positive time', () => {
  const safe = incidentRequest({
    ...known,
    raw: 'private-marker',
    proposal: {
      ...original,
      raw: 'private-marker',
      members: [{ ...member, raw: 'private-marker' }],
    },
    outcome: { ...saved, raw: 'private-marker' },
  })
  assert.doesNotMatch(JSON.stringify(safe), /private-marker|raw/)
  for (const patch of [
    { id: 'f'.repeat(32) },
    { requested_at: original.expires_at },
    { limited: 'false' },
    { requested_at: '2026-10-24T23:59:59.999999Z' },
    { outcome: saved, limited: true },
    { proposal: { ...original, state: 'expired' } },
    {
      proposal: { ...original, members: [{ ...member, opened_at: '2026-10-25T00:00:00.000001Z' }] },
    },
    { outcome: { ...saved, incident_id: 'f'.repeat(32) } },
    { outcome: { ...saved, title: 'Another title' } },
    { outcome: { ...saved, changed_at: original.expires_at } },
    { outcome: { ...saved, members: [{ ...member, current_state: 'not_current' }] } },
    { requested_at: '2026-10-25T00:00:01.000001Z', outcome: saved },
  ])
    assert.throws(() => incidentRequest({ ...unknown, ...patch }), /bounded private record/)
})
test('reserved operator close preserves unknown source without inventing healthy evidence', () => {
  const proposal = incidentPreview({
    ...original,
    id: 'f'.repeat(32),
    action: 'resolve',
    proposed_status: 'resolved',
    revision: 100,
    note: 'Operator workflow closed; health remains separate.',
    members: [
      {
        id: member.id,
        verified_opening: false,
        probe: null,
        opened_at: null,
        anchor_id: null,
        current_state: 'unknown',
        policy_revision: null,
      },
    ],
  })
  const record = incidentRequest({
    id: proposal.id,
    requested_at: stamp,
    proposal,
    limited: false,
    outcome: {
      id: proposal.id,
      incident_id: proposal.incident_id,
      revision: 101,
      action: 'resolve',
      status: 'resolved',
      changed_at: '2026-10-25T00:00:01Z',
      title: proposal.title,
      note: proposal.note,
      members: proposal.members,
    },
  })
  assert.equal(record.outcome?.revision, 101)
  assert.equal(record.outcome?.members[0].verified_opening, false)
  assert.equal(record.outcome?.members[0].current_state, 'unknown')
})
test('request pages keep empty continuation and refuse position duplicate limited and future mismatches', () => {
  assert.equal(
    incidentRequestPage({ ...page, records: [], limited: true, next_start: 20 }, 0).next_start,
    20,
  )
  for (const patch of [
    { start: 20 },
    { next_start: 40 },
    { records: [unknown, unknown] },
    { records: [], next_start: 20, limited: false },
    { checked_at: '2026-10-24T23:59:59Z' },
    { records: [{ ...unknown, limited: true }], limited: false },
  ])
    assert.throws(() => incidentRequestPage({ ...page, ...patch }, 0))
})
test('manual incident restoration cannot resend replace or regress known applied evidence', async () => {
  let writes = 0
  const api = {
    ...incidentsApi,
    apply: async () => {
      writes++
      return known.outcome!
    },
    receipt: async () => {
      throw new ConsoleReadError(404, 'missing')
    },
    record: async () => ({ ...known.outcome!, changed_at: '2026-10-25T00:00:02Z' }),
  }
  const controller = new IncidentsController('account-a', api)
  assert.equal(controller.restoreRequest(unknown), true)
  assert.equal(controller.snapshot().uncertain, true)
  await controller.apply()
  await controller.receipt()
  assert.equal(writes, 0)
  assert.equal(controller.snapshot().uncertain, true)
  const before = controller.snapshot()
  assert.equal(
    controller.restoreRequest({
      ...unknown,
      id: 'f'.repeat(32),
      proposal: { ...unknown.proposal, id: 'f'.repeat(32), incident_id: 'f'.repeat(32) },
    }),
    false,
  )
  assert.equal(controller.snapshot(), before)
  assert.equal(controller.restoreRequest(known), true)
  assert.equal(controller.restoreRequest(unknown), false)
  await controller.record()
  assert.equal(controller.snapshot().preview?.result?.changed_at, known.outcome?.changed_at)
  assert.equal(
    controller.restoreRequest({
      ...known,
      outcome: { ...known.outcome!, changed_at: '2026-10-25T00:00:02Z' },
    }),
    false,
  )
  controller.dispose()
  assert.equal(controller.restoreRequest(unknown), false)
  assert.equal(writes, 0)
})
test('picker never reads on activation and ignores late replies after disposal', async () => {
  let reads = 0,
    release!: (value: typeof unknown) => void,
    signal!: AbortSignal
  const controller = new IncidentRequestsController('account-a', {
    page: async () => {
      reads++
      return page
    },
    record: async (_context, _id, supplied) => {
      reads++
      signal = supplied
      return await new Promise((resolve) => {
        release = resolve
      })
    },
  })
  controller.activate()
  assert.equal(reads, 0)
  await controller.page()
  const pending = controller.inspect(original.id)
  await setImmediate()
  controller.dispose()
  controller.activate()
  release(unknown)
  await pending
  assert.equal(reads, 2)
  assert.equal(signal.aborted, true)
  assert.equal(controller.snapshot().record, null)
  assert.equal(controller.snapshot().page, null)
})
test('actual fixed incident request GETs bind account selection and safe gateway errors', async (t) => {
  const calls: { path: string; options?: RequestInit }[] = []
  let mode = 'read',
    sessions = 0
  t.mock.method(
    globalThis,
    'fetch',
    async (input: string | URL | Request, options?: RequestInit) => {
      const path = String(input)
      calls.push({ path, options })
      if (path === '/api/auth/session') {
        sessions++
        return Response.json({
          state: 'authenticated',
          context_id: mode === 'changed' && sessions > 1 ? 'account-b' : 'account-a',
        })
      }
      if (mode === 'gateway')
        return Response.json({ detail: 'private-gateway-marker' }, { status: 503 })
      return Response.json(path.includes('?') ? page : unknown)
    },
  )
  await incidentRequestsApi.page('account-a', 0, new AbortController().signal)
  await incidentRequestsApi.record('account-a', original.id, new AbortController().signal)
  assert.deepEqual(
    calls.filter((call) => call.path.includes('/incidents/')).map((call) => call.path),
    ['/api/incidents/requests?start=0', '/api/incidents/requests/' + original.id],
  )
  assert(calls.every((call) => !call.options?.method || call.options.method === 'GET'))
  const before = calls.length
  await assert.rejects(incidentRequestsApi.page('account-a', 1, new AbortController().signal))
  await assert.rejects(
    incidentRequestsApi.record('account-a', '../other', new AbortController().signal),
  )
  assert.equal(calls.length, before)
  mode = 'changed'
  sessions = 0
  await assert.rejects(
    incidentRequestsApi.record('account-a', original.id, new AbortController().signal),
    /account changed/,
  )
  mode = 'gateway'
  await assert.rejects(
    incidentRequestsApi.record('account-a', original.id, new AbortController().signal),
    (error: Error) => {
      assert.doesNotMatch(error.message, /private-gateway-marker/)
      return (error as ConsoleReadError).status === 503
    },
  )
})
test('untrusted session text stays private and aborted401 cannot revoke a replacement account', async (t) => {
  const mocked = t.mock.method(authApi, 'session', async () => {
    throw Error('The signed-in account changed. private-marker')
  })
  await assert.rejects(
    incidentRequestsApi.record('account-a', original.id, new AbortController().signal),
    (error: Error) => {
      assert.doesNotMatch(error.message, /private-marker|account changed/)
      return true
    },
  )
  mocked.mock.restore()
  const events: string[] = [],
    previous = Object.getOwnPropertyDescriptor(globalThis, 'window')
  Object.defineProperty(globalThis, 'window', {
    configurable: true,
    value: {
      dispatchEvent: (event: Event) => {
        events.push(event.type)
        return true
      },
    },
  })
  t.after(() => {
    if (previous) Object.defineProperty(globalThis, 'window', previous)
    else Reflect.deleteProperty(globalThis, 'window')
  })
  let release!: (value: Response) => void
  t.mock.method(globalThis, 'fetch', async (input: string | URL | Request) => {
    if (String(input) === '/api/auth/session')
      return Response.json({ state: 'authenticated', context_id: 'account-a' })
    return await new Promise<Response>((resolve) => {
      release = resolve
    })
  })
  const abort = new AbortController(),
    pending = incidentRequestsApi.record('account-a', original.id, abort.signal)
  await setImmediate()
  abort.abort()
  release(Response.json({ detail: 'private-old' }, { status: 401 }))
  await assert.rejects(pending, { name: 'AbortError' })
  assert.deepEqual(events, [])
  const fresh = incidentRequestsApi.record('account-a', original.id, new AbortController().signal)
  await setImmediate()
  release(Response.json({ detail: 'private-current' }, { status: 401 }))
  await assert.rejects(fresh, (error: Error) => {
    assert.doesNotMatch(error.message, /private-current/)
    return (error as ConsoleReadError).status === 401
  })
  assert.deepEqual(events, ['console-session-expired'])
})
