import assert from 'node:assert/strict'
import { test } from 'node:test'
import { alertsApi } from '../src/api/alerts.ts'
import {
  alertEvaluation,
  alertEvidence,
  alertHistory,
  alertPreview,
  alertStatus,
} from '../src/api/alert-evaluation-contract.ts'

const anchor = 'a'.repeat(32)
const eventId = 'b'.repeat(32)
const ticket = 'c'.repeat(32)
const stamp = '2026-10-24T12:00:00.000001Z'
const expires = '2026-10-24T12:02:00.000001Z'
const evidence = {
  anchor_id: anchor,
  decision: 'unknown',
  observations: [
    { job_id: anchor, trace_id: null, finished_at: stamp, observed_at: null, state: 'unknown' },
  ],
}
const event = {
  id: eventId,
  probe: 'portal',
  revision: 1,
  evaluated_at: stamp,
  evidence,
  outcome: 'unknown',
  inbox: false,
  suppressed: false,
  maintenance_window_id: null,
  alert_id: null,
  active_alert: null,
  active_since: null,
}
const preview = {
  id: ticket,
  probe: 'portal',
  revision: 0,
  created_at: stamp,
  expires_at: expires,
  evidence,
  proposed: 'unknown',
  maintenance_revision: 0,
  suppressed: false,
  maintenance_window_id: null,
  state: 'preview',
  result: null,
}
const rule = {
  probe: 'portal',
  revision: 0,
  retained_evaluations: 0,
  archived_evaluations: 0,
  maintenance: { revision: 0, scheduled_windows: 0, changed_at: null, window: null },
  active_alert: null,
  active_since: null,
  active_evidence: null,
  last_evaluation: null,
}
const status = {
  rules: [rule, { ...rule, probe: 'sharing' }],
  latest_job_id: anchor,
  checked_at: stamp,
}
const history = { events: [event], view: 'recent', next_start: -1, checked_at: stamp }
const refused = /bounded private record/

test('all ordinary alert projections discard unknown nested response fields', () => {
  const privateEvidence = {
    ...evidence,
    raw: 'synthetic-private-marker',
    observations: [{ ...evidence.observations[0], raw: 'synthetic-private-marker' }],
  }
  const records = [
    alertEvidence(privateEvidence),
    alertEvaluation({ ...event, evidence: privateEvidence, raw: 'synthetic-private-marker' }),
    alertPreview({ ...preview, evidence: privateEvidence, raw: 'synthetic-private-marker' }),
    alertHistory(
      {
        ...history,
        events: [{ ...event, evidence: privateEvidence, raw: 'synthetic-private-marker' }],
      },
      0,
      'recent',
    ),
    alertStatus({
      ...status,
      raw: 'synthetic-private-marker',
      rules: [
        {
          ...rule,
          raw: 'synthetic-private-marker',
          maintenance: { ...rule.maintenance, raw: 'synthetic-private-marker' },
        },
        status.rules[1],
      ],
    }),
  ]
  for (const record of records)
    assert.doesNotMatch(JSON.stringify(record), /synthetic-private-marker|raw/)
})

test('status requires both fixed policies, current counts and coherent active/latest records', () => {
  for (const rules of [
    [rule],
    [rule, rule],
    [rule, { ...rule, probe: 'other' }],
    [{ ...rule, retained_evaluations: undefined }, status.rules[1]],
    [{ ...rule, archived_evaluations: 1001 }, status.rules[1]],
    [{ ...rule, retained_evaluations: 102 }, status.rules[1]],
    [{ ...rule, maintenance: null }, status.rules[1]],
    [{ ...rule, active_since: stamp }, status.rules[1]],
    [{ ...rule, active_evidence: evidence }, status.rules[1]],
    [{ ...rule, revision: 1 }, status.rules[1]],
    [
      {
        ...rule,
        revision: 1,
        retained_evaluations: 1,
        last_evaluation: { ...event, probe: 'sharing' },
      },
      status.rules[1],
    ],
    [
      { ...rule, revision: 1, retained_evaluations: 1, last_evaluation: { ...event, revision: 2 } },
      status.rules[1],
    ],
  ])
    assert.throws(() => alertStatus({ ...status, rules }), refused)
  const archived = alertStatus({
    ...status,
    rules: [
      {
        ...rule,
        revision: 5,
        retained_evaluations: 1,
        archived_evaluations: 2,
        last_evaluation: event,
      },
      status.rules[1],
    ],
  })
  assert.equal(archived.rules[0].revision, 5)
  assert.equal(archived.rules[0].retained_evaluations, 1)
})

test('evidence remains partial unknown while invalid types, identifiers, times and overflow refuse', () => {
  assert.equal(alertEvidence({ ...evidence, observations: [] }).decision, 'unknown')
  for (const patch of [
    { decision: 'healthy-looking' },
    { anchor_id: 'raw-private-value' },
    { observations: null },
    { observations: Array(4).fill(evidence.observations[0]) },
    { observations: [{ ...evidence.observations[0], job_id: 123 }] },
    { observations: [{ ...evidence.observations[0], state: 'offline' }] },
    { observations: [{ ...evidence.observations[0], finished_at: '2026-02-30T12:00:00Z' }] },
    { observations: [{ ...evidence.observations[0], observed_at: '2026-10-24T12:00:00+02:00' }] },
  ])
    assert.throws(() => alertEvidence({ ...evidence, ...patch }), refused)
})

test('events validate outcome, inbox, suppression and opening/recovery references', () => {
  const opening = {
    ...event,
    outcome: 'opened',
    inbox: true,
    alert_id: eventId,
    active_alert: eventId,
    active_since: stamp,
  }
  assert.equal(alertEvaluation(opening).active_alert, eventId)
  assert.equal(
    alertEvaluation({ ...opening, suppressed: true, maintenance_window_id: ticket, inbox: false })
      .inbox,
    false,
  )
  assert.equal(
    alertEvaluation({ ...event, outcome: 'recovered', inbox: true, alert_id: ticket }).active_alert,
    null,
  )
  for (const patch of [
    { revision: 0 },
    { revision: '1' },
    { inbox: 'false' },
    { suppressed: null },
    { outcome: 'opened', inbox: true },
    { outcome: 'recovered', inbox: true },
    { active_alert: ticket },
    { alert_id: ticket },
    { inbox: true },
    { suppressed: true, maintenance_window_id: ticket },
    { maintenance_window_id: ticket },
  ])
    assert.throws(() => alertEvaluation({ ...event, ...patch }), refused)
})

test('history binds explicit view and next page and refuses duplicate or oversized event pages', () => {
  assert.equal(alertHistory({ ...history, next_start: 20 }, 0, 'recent').next_start, 20)
  assert.equal(alertHistory({ ...history, view: 'archived' }, 0, 'archived').view, 'archived')
  for (const patch of [
    { view: 'archived' },
    { next_start: 1 },
    { next_start: '20' },
    { events: [event, event] },
    { events: Array(21).fill(event) },
    { events: null },
  ])
    assert.throws(() => alertHistory({ ...history, ...patch }, 0, 'recent'), refused)
})

test('applied previews bind proposal, result and exact microsecond half-open lifetime', () => {
  const applied = {
    ...preview,
    state: 'applied',
    result: { ...event, evaluated_at: '2026-10-24T12:02:00.000000+00:00' },
  }
  assert.equal(alertPreview(applied).result?.id, eventId)
  assert.equal(alertPreview({ ...preview, state: 'expired' }).state, 'expired')
  for (const patch of [
    { expires_at: '2026-10-24T12:02:00.000002Z' },
    { state: 'applied', result: null },
    { state: 'preview', result: event },
    { state: 'expired', result: event },
    { state: 'applied', result: { ...event, evaluated_at: expires } },
    { state: 'applied', result: { ...event, evaluated_at: '2026-10-24T12:00:00.000000Z' } },
    { state: 'applied', result: { ...event, revision: 2 } },
    { state: 'applied', result: { ...event, probe: 'sharing' } },
    { state: 'applied', result: { ...event, evidence: { ...evidence, anchor_id: ticket } } },
    { maintenance_revision: 201 },
  ])
    assert.throws(() => alertPreview({ ...preview, ...patch }), refused)
})

test('real API withholds malformed successful JSON on every ordinary alert route without retrying', async (t) => {
  const session = {
    state: 'authenticated',
    context_id: 'synthetic-account',
    csrf_token: 'synthetic-csrf',
  }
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
  const calls: string[] = []
  t.mock.method(globalThis, 'fetch', async (path: string) => {
    calls.push(path)
    return Response.json(
      path === '/api/auth/session' ? session : { raw: 'synthetic-private-marker' },
    )
  })
  const signal = new AbortController().signal
  for (const invoke of [
    () => alertsApi.status(signal),
    () => alertsApi.history(0, signal),
    () => alertsApi.preview(session.context_id, 'portal', anchor, 0, signal),
    () => alertsApi.apply(session.context_id, ticket, signal),
    () => alertsApi.receipt(ticket, signal),
  ]) {
    calls.length = 0
    await assert.rejects(invoke(), refused)
    assert.equal(calls.filter((path) => path !== '/api/auth/session').length, 1)
  }
})
