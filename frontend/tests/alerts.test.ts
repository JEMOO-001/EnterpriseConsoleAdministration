import assert from 'node:assert/strict'
import { test } from 'node:test'
import { setImmediate } from 'node:timers/promises'
import { alertsApi, ALERT_REVISION_LIMIT, canPreviewRule } from '../src/api/alerts.ts'
import type { AlertsStatus, Preview, Evaluation, AlertHistory } from '../src/api/alerts.ts'
import { AlertsController } from '../src/features/alerts/alerts-controller.ts'
import { ConsoleReadError } from '../src/api/session-read.ts'

const anchor = 'a'.repeat(32)
const ticketId = 'b'.repeat(32)
const eventId = 'c'.repeat(32)
const stamp = '2026-10-24T01:00:00Z'
const evidence = {
  anchor_id: anchor,
  decision: 'unknown' as const,
  observations: [
    {
      job_id: anchor,
      trace_id: eventId,
      finished_at: stamp,
      observed_at: stamp,
      state: 'down' as const,
    },
  ],
}
const recoveryEvidence = {
  ...evidence,
  decision: 'healthy' as const,
  observations: [0, 1].map((number) => ({
    ...evidence.observations[0],
    state: 'healthy' as const,
    job_id: number ? eventId : anchor,
    trace_id: number ? ticketId : eventId,
    observed_at: new Date(Date.parse(stamp) - 5000 - number * 30_000).toISOString(),
    finished_at: new Date(Date.parse(stamp) - 5000 - number * 30_000 + 1000).toISOString(),
  })),
}
const openingEvidence = {
  ...evidence,
  anchor_id: 'd'.repeat(32),
  decision: 'down' as const,
  observations: ['d', 'e', 'f'].map((letter, number) => ({
    ...evidence.observations[0],
    state: 'down' as const,
    job_id: letter.repeat(32),
    trace_id: letter.repeat(32),
    observed_at: new Date(Date.parse(stamp) - 300_000 - number * 30_000).toISOString(),
    finished_at: new Date(Date.parse(stamp) - 300_000 - number * 30_000 + 1000).toISOString(),
  })),
}
const preview: Preview = {
  id: ticketId,
  probe: 'portal',
  revision: 0,
  created_at: stamp,
  expires_at: '2026-10-24T01:02:00Z',
  evidence,
  proposed: 'unknown',
  state: 'preview',
  result: null,
}
const result: Evaluation = {
  id: eventId,
  probe: 'portal',
  revision: 1,
  evaluated_at: stamp,
  evidence,
  outcome: 'unknown',
  inbox: false,
  alert_id: null,
  active_alert: null,
  active_since: null,
}
const status: AlertsStatus = {
  rules: [
    {
      probe: 'portal',
      revision: 0,
      retained_evaluations: 0,
      archived_evaluations: 0,
      maintenance: { revision: 0, scheduled_windows: 0, changed_at: null, window: null },
      active_alert: null,
      active_since: null,
      active_evidence: null,
      last_evaluation: null,
    },
    {
      probe: 'sharing',
      revision: 0,
      retained_evaluations: 0,
      archived_evaluations: 0,
      maintenance: { revision: 0, scheduled_windows: 0, changed_at: null, window: null },
      active_alert: null,
      active_since: null,
      active_evidence: null,
      last_evaluation: null,
    },
  ],
  checked_at: stamp,
  latest_job_id: anchor,
}
const history: AlertHistory = { events: [], next_start: -1, checked_at: stamp }
const session = { state: 'authenticated', context_id: 'account-a', csrf_token: 'synthetic-csrf' }

function api() {
  return {
    status: async () => status,
    history: async () => history,
    inspection: async () => ({ status, history }),
    preview: async () => preview,
    apply: async () => result,
    receipt: async () => ({ ...preview, state: 'applied' as const, result }),
  }
}

test('preview requires explicit confirmation call; duplicate clicks do not dispatch twice', async () => {
  let writes = 0
  let release!: (value: Evaluation) => void
  const adapter = api()
  adapter.apply = () => {
    writes++
    return new Promise((resolve) => {
      release = resolve
    })
  }
  const controller = new AlertsController('account-a', adapter)
  await controller.load()
  await controller.preview('portal')
  assert.equal(writes, 0)
  const first = controller.apply()
  await controller.apply()
  assert.equal(writes, 1)
  release(result)
  await first
  assert.equal(controller.snapshot().preview?.state, 'applied')
  await controller.apply()
  assert.equal(writes, 1)
  controller.dispose()
})

test('lost apply response stays uncertain through status refresh; receipt resolves without replay', async () => {
  let writes = 0
  const adapter = api()
  adapter.apply = async () => {
    writes++
    throw new Error('synthetic-lost-reply')
  }
  const controller = new AlertsController('account-a', adapter)
  await controller.load()
  await controller.preview('portal')
  await controller.apply()
  assert.equal(controller.snapshot().uncertain, true)
  controller.discard()
  await controller.load()
  await controller.preview('sharing')
  await controller.apply()
  assert.equal(writes, 1)
  assert.equal(controller.snapshot().uncertain, true)
  await controller.receipt()
  assert.equal(controller.snapshot().uncertain, false)
  assert.equal(controller.snapshot().preview?.result?.id, eventId)
  assert.equal(writes, 1)
})

test('wrong policy or anchor preview is withheld and cannot enable evaluation', async () => {
  for (const wrong of [
    { ...preview, probe: 'sharing' as const },
    { ...preview, evidence: { ...evidence, anchor_id: eventId } },
    { ...preview, revision: 1 },
  ]) {
    let writes = 0
    const adapter = api()
    adapter.preview = async () => wrong
    adapter.apply = async () => {
      writes++
      return result
    }
    const controller = new AlertsController('account-a', adapter)
    await controller.load()
    await controller.preview('portal')
    assert.equal(controller.snapshot().preview, null)
    assert.match(controller.snapshot().error!, /does not match/)
    await controller.apply()
    assert.equal(writes, 0)
  }
})

test('wrong receipt preserves uncertain outcome and original ticket', async () => {
  const adapter = api()
  adapter.apply = async () => {
    throw new Error('lost')
  }
  adapter.receipt = async () => ({ ...preview, id: eventId, state: 'applied', result })
  const controller = new AlertsController('account-a', adapter)
  await controller.load()
  await controller.preview('portal')
  await controller.apply()
  await controller.receipt()
  assert.equal(controller.snapshot().uncertain, true)
  assert.equal(controller.snapshot().preview?.id, ticketId)
})

test('an apply outcome that was not previewed is withheld and never enables a resend', async () => {
  let writes = 0
  const adapter = api()
  adapter.apply = async () => {
    writes++
    return { ...result, outcome: 'opened' }
  }
  const controller = new AlertsController('account-a', adapter)
  await controller.load()
  await controller.preview('portal')
  await controller.apply()
  assert.equal(controller.snapshot().uncertain, true)
  assert.equal(controller.snapshot().preview?.result, null)
  assert.match(controller.snapshot().error!, /does not match/)
  await controller.apply()
  assert.equal(writes, 1)
})

test('an applied receipt must bind its result and proposal to the original preview', async () => {
  const mismatched: Preview[] = [
    { ...preview, state: 'applied', result: { ...result, probe: 'sharing' } },
    { ...preview, state: 'applied', result: { ...result, revision: 2 } },
    { ...preview, state: 'applied', result: { ...result, outcome: 'opened' } },
    {
      ...preview,
      state: 'applied',
      result: { ...result, evidence: { ...evidence, anchor_id: eventId } },
    },
    { ...preview, state: 'applied', result: null },
    { ...preview, state: 'applied', proposed: 'opened', result },
    { ...preview, state: 'preview', result },
  ]
  for (const reply of mismatched) {
    let writes = 0
    const adapter: typeof alertsApi = {
      ...api(),
      apply: async () => {
        writes++
        throw new Error('synthetic lost reply')
      },
      receipt: async () => reply,
    }
    const controller = new AlertsController('account-a', adapter)
    await controller.load()
    await controller.preview('portal')
    await controller.apply()
    await controller.receipt()
    assert.equal(controller.snapshot().uncertain, true)
    assert.equal(controller.snapshot().preview?.id, ticketId)
    assert.equal(controller.snapshot().preview?.result, null)
    assert.match(controller.snapshot().error!, /does not match/)
    await controller.apply()
    assert.equal(writes, 1)
  }
})

test('a receipt without an applied result cannot resolve a lost apply outcome', async () => {
  for (const receiptState of ['preview', 'expired'] as const) {
    let writes = 0
    const adapter: typeof alertsApi = {
      ...api(),
      apply: async () => {
        writes++
        throw new Error('synthetic lost reply')
      },
      receipt: async () => ({ ...preview, state: receiptState }),
    }
    const controller = new AlertsController('account-a', adapter)
    await controller.load()
    await controller.preview('portal')
    await controller.apply()
    await controller.receipt()
    assert.equal(controller.snapshot().uncertain, true)
    assert.equal(controller.snapshot().preview?.result, null)
    await controller.apply()
    controller.discard()
    assert.equal(controller.snapshot().preview?.id, ticketId)
    assert.equal(writes, 1)
  }
})

test('a terminal applied ticket cannot regress into a reusable preview', async () => {
  let writes = 0
  const adapter: typeof alertsApi = {
    ...api(),
    apply: async () => {
      writes++
      return result
    },
    receipt: async () => preview,
  }
  const controller = new AlertsController('account-a', adapter)
  await controller.load()
  await controller.preview('portal')
  await controller.apply()
  await controller.receipt()
  assert.equal(controller.snapshot().preview?.state, 'applied')
  assert.equal(controller.snapshot().preview?.result?.id, eventId)
  assert.match(controller.snapshot().error!, /does not match/)
  await controller.apply()
  assert.equal(writes, 1)
})

test('unknown evaluation dismissal requires bound fresh reads and literal acknowledgement without replay', async () => {
  for (const reason of ['missing', 'preview', 'expired'] as const) {
    let writes = 0
    let inspections = 0
    const nextTicket = { ...preview, id: 'd'.repeat(32) }
    const adapter: typeof alertsApi = {
      ...api(),
      apply: async () => {
        writes++
        throw new Error('lost reply')
      },
      receipt: async () => {
        if (reason === 'missing') throw new ConsoleReadError(404, 'Receipt unavailable')
        return { ...preview, state: reason }
      },
      inspection: async () => {
        inspections++
        return { status, history }
      },
    }
    const controller = new AlertsController('account-a', adapter)
    await controller.load()
    await controller.preview('portal')
    await controller.apply()
    await controller.receipt()
    assert.equal(controller.snapshot().uncertain, true)
    assert.equal(controller.snapshot().recovery, null)
    await controller.inspectForDismissal()
    const review = controller.snapshot().recovery!
    assert.equal(review.previewId, ticketId)
    assert.equal(review.probe, 'portal')
    assert.equal(review.revision, 0)
    assert.equal(review.anchorId, anchor)
    assert.equal(inspections, 1)
    assert.equal(controller.snapshot().status, status)
    assert.equal(controller.snapshot().history, history)
    controller.discard()
    controller.dismissUnknown(review, false)
    controller.dismissUnknown({ ...review }, true)
    controller.dismissUnknown(review, 1 as unknown as boolean)
    assert.equal(controller.snapshot().preview?.id, ticketId)
    assert.equal(controller.snapshot().uncertain, true)
    controller.dismissUnknown(review, true)
    controller.dismissUnknown(review, true)
    assert.equal(controller.snapshot().preview, null)
    assert.equal(controller.snapshot().uncertain, false)
    assert.equal(controller.snapshot().unresolved.length, 1)
    assert.equal(controller.snapshot().unresolved[0].previewId, ticketId)
    assert.equal(controller.snapshot().status, null)
    assert.equal(writes, 1)
    await controller.preview('portal')
    assert.equal(controller.snapshot().preview, null)
    await controller.load()
    // A purported new preview must not resurrect a dismissed ticket.
    await controller.preview('portal')
    assert.equal(controller.snapshot().preview, null)
    adapter.preview = async () => nextTicket
    await controller.preview('portal')
    assert.equal(controller.snapshot().preview?.id, nextTicket.id)
    assert.equal(writes, 1)
    controller.dispose()
    assert.equal(controller.snapshot().unresolved.length, 0)
  }
})

test('receipt outages and malformed or failed record reads cannot authorize local dismissal', async () => {
  for (const failure of [
    503,
    401,
    'network',
    'status',
    'malformed-status',
    'malformed-history',
    'malformed-event',
  ]) {
    let inspections = 0
    const adapter: typeof alertsApi = {
      ...api(),
      apply: async () => {
        throw new Error('lost')
      },
      receipt: async () => {
        if (typeof failure === 'number') throw new ConsoleReadError(failure, 'Unavailable')
        if (failure === 'network') throw new TypeError('network')
        throw new ConsoleReadError(404, 'Receipt unavailable')
      },
      inspection: async () => {
        inspections++
        if (failure === 'status') throw new Error('records unavailable')
        return {
          status: failure === 'malformed-status' ? { ...status, rules: [] } : status,
          history:
            failure === 'malformed-history'
              ? { ...history, checked_at: 'invalid' }
              : failure === 'malformed-event'
                ? { ...history, events: [null as unknown as Evaluation] }
                : history,
        }
      },
    }
    const controller = new AlertsController('account-a', adapter)
    await controller.load()
    await controller.preview('portal')
    await controller.apply()
    await controller.inspectForDismissal()
    assert.equal(controller.snapshot().recovery, null)
    assert.equal(controller.snapshot().uncertain, true)
    assert.equal(controller.snapshot().preview?.id, ticketId)
    assert.equal(
      inspections,
      ['status', 'malformed-status', 'malformed-history', 'malformed-event'].includes(
        String(failure),
      )
        ? 1
        : 0,
    )
    controller.dispose()
  }
})

test('replacement reads revoke dismissal acknowledgement and late disposed reads cannot authorize it', async () => {
  const adapter: typeof alertsApi = {
    ...api(),
    apply: async () => {
      throw new Error('lost')
    },
    receipt: async () => {
      throw new ConsoleReadError(404, 'Receipt unavailable')
    },
  }
  const controller = new AlertsController('account-a', adapter)
  await controller.load()
  await controller.preview('portal')
  await controller.apply()
  await controller.inspectForDismissal()
  const oldReview = controller.snapshot().recovery!
  await controller.load()
  controller.dismissUnknown(oldReview, true)
  assert.equal(controller.snapshot().preview?.id, ticketId)
  await controller.inspectForDismissal()
  const newerReview = controller.snapshot().recovery!
  controller.dismissUnknown(oldReview, true)
  assert.equal(controller.snapshot().recovery, newerReview)
  let finish!: (value: { status: AlertsStatus; history: AlertHistory }) => void
  adapter.inspection = () =>
    new Promise((resolve) => {
      finish = resolve
    })
  const pending = controller.inspectForDismissal()
  await Promise.resolve()
  assert.equal(controller.snapshot().recovery, null)
  controller.dismissUnknown(newerReview, true)
  assert.equal(controller.snapshot().preview?.id, ticketId)
  controller.dispose()
  finish({ status, history })
  await pending
  assert.equal(controller.snapshot().recovery, null)
  assert.equal(controller.snapshot().preview, null)
})

test('a matching terminal receipt resolves during dismissal review without preparing an unknown close', async () => {
  let reads = 0
  const adapter: typeof alertsApi = {
    ...api(),
    apply: async () => {
      throw new Error('lost')
    },
    inspection: async () => {
      reads++
      return { status, history }
    },
  }
  const controller = new AlertsController('account-a', adapter)
  await controller.load()
  await controller.preview('portal')
  await controller.apply()
  await controller.inspectForDismissal()
  assert.equal(controller.snapshot().preview?.result?.id, eventId)
  assert.equal(controller.snapshot().uncertain, false)
  assert.equal(controller.snapshot().recovery, null)
  assert.equal(reads, 0)
})

test('refresh errors withhold previous status and history', async () => {
  const adapter = api()
  const controller = new AlertsController('account-a', adapter)
  await controller.load()
  assert.ok(controller.snapshot().status)
  adapter.status = async () => {
    throw new Error('storage unavailable')
  }
  await controller.load()
  assert.equal(controller.snapshot().status, null)
  assert.equal(controller.snapshot().history, null)
  assert.match(controller.snapshot().error!, /storage unavailable/)
})

test('disposal aborts requests and withholds late private state even when adapter ignores abort', async () => {
  let finish!: (value: Preview) => void
  let signal: AbortSignal | undefined
  const adapter: typeof alertsApi = {
    ...api(),
    preview: async (_context, _probe, _anchor, _revision, current) => {
      signal = current
      return new Promise((resolve) => {
        finish = resolve
      })
    },
  }
  const controller = new AlertsController('account-a', adapter)
  await controller.load()
  const pending = controller.preview('portal')
  controller.dispose()
  assert.equal(signal?.aborted, true)
  finish(preview)
  await pending
  assert.equal(controller.snapshot().preview, null)
  assert.equal(controller.snapshot().status, null)
})

test('reactivation starts a fresh read and ignores the previous effect lifecycle reply', async () => {
  let finish!: (value: AlertsStatus) => void
  let calls = 0
  const adapter = api()
  adapter.status = async () => {
    calls++
    if (calls === 1)
      return new Promise((resolve) => {
        finish = resolve
      })
    return { ...status, latest_job_id: eventId }
  }
  const controller = new AlertsController('account-a', adapter)
  const old = controller.activate()
  controller.dispose()
  await controller.activate()
  finish(status)
  await old
  assert.equal(controller.snapshot().status?.latest_job_id, eventId)
  assert.equal(calls, 2)
  controller.dispose()
})

test('real API validates closed selectors and binds same-account CSRF before one POST', async (t) => {
  const calls: { path: string; options?: RequestInit }[] = []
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
  t.mock.method(globalThis, 'fetch', async (path: string, options?: RequestInit) => {
    calls.push({ path, options })
    return Response.json(path === '/api/auth/session' ? session : preview)
  })
  const signal = new AbortController().signal
  assert.throws(() => alertsApi.preview('account-a', 'portal', 'invalid', 0, signal))
  assert.throws(() => alertsApi.history(1, signal))
  assert.equal(calls.length, 0)
  await assert.rejects(
    alertsApi.preview('account-b', 'portal', anchor, 0, signal),
    /account changed/,
  )
  assert.deepEqual(
    calls.map((call) => call.path),
    ['/api/auth/session'],
  )
  calls.length = 0
  await alertsApi.preview('account-a', 'portal', anchor, 0, signal)
  assert.deepEqual(
    calls.map((call) => call.path),
    ['/api/auth/session', '/api/alerts/preview'],
  )
  const sent = calls[1].options!
  assert.equal(sent.method, 'POST')
  assert.equal(new Headers(sent.headers).get('X-CSRF-Token'), session.csrf_token)
  assert.deepEqual(JSON.parse(String(sent.body)), {
    probe: 'portal',
    anchor_id: anchor,
    revision: 0,
  })
})

test('real receipt and recovery reads preserve refusal kinds and verify the account before and after inspection', async (t) => {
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
  for (const refusal of [404, 503, 401, 'network', 'account-change', 'expired']) {
    const calls: { path: string; method: string }[] = []
    let sessionReads = 0
    const mock = t.mock.method(globalThis, 'fetch', async (path: string, options?: RequestInit) => {
      calls.push({ path, method: options?.method ?? 'GET' })
      if (path === '/api/auth/session') {
        sessionReads++
        return Response.json(
          refusal === 'account-change' && sessionReads >= 4
            ? { ...session, context_id: 'account-b' }
            : session,
        )
      }
      if (path === '/api/alerts/preview') return Response.json(preview, { status: 201 })
      if (path === '/api/alerts/evaluate')
        return Response.json({ detail: 'Lost reply' }, { status: 502 })
      if (path.includes('/previews/')) {
        if (refusal === 'network') throw new TypeError('network')
        if (refusal === 'expired') return Response.json({ ...preview, state: 'expired' })
        return Response.json(
          { detail: 'Receipt unavailable' },
          { status: typeof refusal === 'number' ? refusal : 404 },
        )
      }
      assert.equal(options?.cache, 'no-store')
      return Response.json(path === '/api/alerts' ? status : history)
    })
    const controller = new AlertsController('account-a')
    await controller.load()
    await controller.preview('portal')
    await controller.apply()
    await controller.inspectForDismissal()
    assert.equal(controller.snapshot().uncertain, true)
    const allowed = refusal === 404 || refusal === 'expired'
    assert.equal(!!controller.snapshot().recovery, allowed)
    assert.equal(
      calls.filter((call) => call.method === 'POST' && call.path === '/api/alerts/evaluate').length,
      1,
    )
    assert.equal(calls.filter((call) => call.method === 'POST').length, 2)
    if (allowed || refusal === 'account-change') {
      assert.equal(sessionReads, 4)
      assert.equal(calls.filter((call) => call.path === '/api/alerts/history?start=0').length, 2)
    } else assert.equal(sessionReads, 2)
    controller.dispose()
    mock.mock.restore()
  }
})

test('failed parallel recovery reads abort the remaining late 401 before account disposal', async (t) => {
  const events: string[] = []
  const previous = Object.getOwnPropertyDescriptor(globalThis, 'window')
  Object.defineProperty(globalThis, 'window', {
    configurable: true,
    value: { dispatchEvent: (event: Event) => events.push(event.type) },
  })
  t.after(() =>
    previous
      ? Object.defineProperty(globalThis, 'window', previous)
      : Reflect.deleteProperty(globalThis, 'window'),
  )
  let sessionReads = 0
  let finish!: (response: Response) => void
  let heldSignal: AbortSignal | undefined
  t.mock.method(globalThis, 'fetch', async (path: string, options?: RequestInit) => {
    if (path === '/api/auth/session') {
      sessionReads++
      return Response.json(session)
    }
    if (path === '/api/alerts/preview') return Response.json(preview, { status: 201 })
    if (path === '/api/alerts/evaluate') return Response.json({ detail: 'Lost' }, { status: 502 })
    if (path.includes('/previews/'))
      return Response.json({ detail: 'Unavailable' }, { status: 404 })
    if (sessionReads >= 3) {
      if (path === '/api/alerts') {
        heldSignal = options?.signal as AbortSignal
        return new Promise<Response>((resolve) => {
          finish = resolve
        })
      }
      return Response.json({ detail: 'History unavailable' }, { status: 503 })
    }
    return Response.json(path === '/api/alerts' ? status : history)
  })
  const controller = new AlertsController('account-a')
  await controller.load()
  await controller.preview('portal')
  await controller.apply()
  events.length = 0
  await controller.inspectForDismissal()
  assert.equal(controller.snapshot().recovery, null)
  assert.equal(controller.snapshot().uncertain, true)
  controller.dispose()
  finish(Response.json({ detail: 'Late old account' }, { status: 401 }))
  await setImmediate()
  assert.deepEqual(events, [])
  assert.equal(heldSignal?.aborted, true)
})

test('eight local unresolved references are retained and a ninth dismissal stays locked', async () => {
  let number = 0
  let current = preview
  let reads = 0
  const adapter: typeof alertsApi = {
    ...api(),
    preview: async () => current,
    apply: async () => {
      throw new Error('lost')
    },
    receipt: async () => {
      throw new ConsoleReadError(404, 'Receipt unavailable')
    },
    inspection: async () => {
      reads++
      return { status, history }
    },
  }
  const controller = new AlertsController('account-a', adapter)
  for (; number < 9; number++) {
    current = { ...preview, id: (number + 1).toString(16).padStart(32, '0') }
    await controller.load()
    await controller.preview('portal')
    await controller.apply()
    await controller.inspectForDismissal()
    if (number < 8) controller.dismissUnknown(controller.snapshot().recovery!, true)
  }
  assert.equal(reads, 8)
  assert.equal(controller.snapshot().unresolved.length, 8)
  assert.equal(new Set(controller.snapshot().unresolved.map((item) => item.previewId)).size, 8)
  assert.equal(controller.snapshot().uncertain, true)
  assert.equal(controller.snapshot().preview?.id, current.id)
  assert.equal(controller.snapshot().recovery, null)
})

test('preview availability keeps the reserved slot for an active policy and hides terminal capacity', () => {
  // Preserve coverage of older controller adapters without explicit retained counts.
  const rule = { ...status.rules[0], retained_evaluations: undefined }
  assert.equal(canPreviewRule({ ...rule, revision: 99 }), true)
  assert.equal(canPreviewRule({ ...rule, revision: 100 }), false)
  assert.equal(canPreviewRule({ ...rule, revision: 100, active_alert: eventId }), true)
  assert.equal(canPreviewRule({ ...rule, revision: 101, active_alert: eventId }), false)
  assert.equal(canPreviewRule({ ...rule, revision: 100, active_alert: 'invalid' }), false)
})

test('controller binds the reserved recovery reply and accepts its revision101 history on a later unknown review', async () => {
  const healthy = recoveryEvidence
  const reserved: Preview = { ...preview, revision: 100, proposed: 'recovered', evidence: healthy }
  const settled: Evaluation = {
    ...result,
    id: '9'.repeat(32),
    revision: 101,
    evidence: healthy,
    outcome: 'recovered',
    inbox: true,
    alert_id: eventId,
  }
  const capped: AlertsStatus = {
    ...status,
    rules: [
      {
        ...status.rules[0],
        revision: 100,
        retained_evaluations: 100,
        active_alert: eventId,
        active_since: '2026-10-24T00:56:00Z',
        active_evidence: openingEvidence,
      },
      status.rules[1],
    ],
  }
  let reads = 0
  const adapter: typeof alertsApi = {
    ...api(),
    status: async () => capped,
    preview: async () => reserved,
    apply: async () => settled,
    receipt: async () => ({ ...reserved, state: 'applied', result: settled }),
  }
  const controller = new AlertsController('account-a', adapter)
  await controller.load()
  await controller.preview('portal')
  await controller.apply()
  assert.equal(controller.snapshot().preview?.result?.revision, 101)
  await controller.receipt()
  assert.equal(controller.snapshot().uncertain, false)
  controller.discard()
  adapter.preview = async () => ({ ...preview, probe: 'sharing' })
  adapter.apply = async () => {
    throw new Error('lost other policy reply')
  }
  adapter.receipt = async () => {
    throw new ConsoleReadError(404, 'unavailable')
  }
  adapter.inspection = async () => {
    reads++
    return {
      status: {
        ...capped,
        rules: [
          {
            ...status.rules[0],
            revision: 101,
            retained_evaluations: 101,
            last_evaluation: settled,
          },
          status.rules[1],
        ],
      },
      history: { ...history, events: [settled] },
    }
  }
  await controller.preview('sharing')
  await controller.apply()
  await controller.inspectForDismissal()
  assert.equal(reads, 1)
  assert.ok(controller.snapshot().recovery)
  controller.dispose()
})

test('real alert API admits the policy revision while refusing out-of-range or coerced revisions', async (t) => {
  const calls: { path: string; options?: RequestInit }[] = []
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
  t.mock.method(globalThis, 'fetch', async (path: string, options?: RequestInit) => {
    calls.push({ path, options })
    return Response.json(
      path === '/api/auth/session'
        ? session
        : { ...preview, revision: 100, proposed: 'recovered', evidence: recoveryEvidence },
    )
  })
  const signal = new AbortController().signal
  const answer = await alertsApi.preview('account-a', 'portal', anchor, 100, signal)
  assert.equal(answer.revision, 100)
  assert.deepEqual(
    calls.map((call) => call.path),
    ['/api/auth/session', '/api/alerts/preview'],
  )
  assert.equal(JSON.parse(String(calls[1].options?.body)).revision, 100)
  calls.length = 0
  for (const invalid of [ALERT_REVISION_LIMIT, -1, 100.5, '100' as unknown as number])
    assert.throws(() => alertsApi.preview('account-a', 'portal', anchor, invalid, signal))
  assert.equal(calls.length, 0)
})

test('real API ignores aborted late 401 without expiring a replacement account', async (t) => {
  const events: string[] = []
  const previous = Object.getOwnPropertyDescriptor(globalThis, 'window')
  Object.defineProperty(globalThis, 'window', {
    configurable: true,
    value: { dispatchEvent: (event: Event) => events.push(event.type) },
  })
  t.after(() =>
    previous
      ? Object.defineProperty(globalThis, 'window', previous)
      : Reflect.deleteProperty(globalThis, 'window'),
  )
  let finish!: (response: Response) => void
  t.mock.method(
    globalThis,
    'fetch',
    () =>
      new Promise<Response>((resolve) => {
        finish = resolve
      }),
  )
  const request = new AbortController()
  const pending = alertsApi.status(request.signal)
  request.abort()
  finish(Response.json({ detail: 'old account ended' }, { status: 401 }))
  await assert.rejects(pending, { name: 'AbortError' })
  assert.deepEqual(events, [])
})
