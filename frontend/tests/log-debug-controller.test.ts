import assert from 'node:assert/strict'
import { test } from 'node:test'
import type { LogDebugPreview, LogDebugResponse, LogDebugStatus } from '../src/api/log-debug.ts'
import {
  emptyLogDebugSnapshot,
  LogDebugController,
  type LogDebugClient,
} from '../src/features/monitoring/log-debug-controller.ts'
import { selectLoggingView } from '../src/features/monitoring/log-debug-selection.ts'

const A = 'a'.repeat(32)
const B = 'b'.repeat(32)
const BASE = Date.parse('2026-10-15T10:00:00Z')
const iso = (time: number) => new Date(time).toISOString()

function preview(id = A, source = 'Portal'): LogDebugResponse<LogDebugPreview> {
  return {
    traceId: 'c'.repeat(32),
    data: {
      id,
      source,
      captured_at: iso(BASE),
      created_at: iso(BASE),
      expires_at: iso(BASE + 120_000),
      previous_level: 'OFF',
      requested_level: 'FINE',
      window_seconds: 900,
      max_log_file_age_days: 0,
      max_error_reports_count: source === 'Portal' ? null : 0,
      directory_preserved: true,
      restoration_required: true,
      impact:
        source === 'Portal' ? 'Portal-wide logging change' : 'Server-site-wide logging change',
    },
  }
}

function status(
  id = A,
  source = 'Portal',
  change: Partial<LogDebugStatus> = {},
): LogDebugResponse<LogDebugStatus> {
  return {
    traceId: null,
    data: {
      id,
      source,
      captured_at: iso(BASE),
      created_at: iso(BASE),
      expires_at: iso(BASE + 120_000),
      updated_at: iso(BASE + 10_000),
      previous_level: 'OFF',
      requested_level: 'FINE',
      state: 'active',
      restore_due_at: iso(BASE + 900_000),
      overdue: false,
      original_attempt: 'reported',
      restoration_attempt: 'not_started',
      evidence_code: 'fine_confirmed',
      evidence_at: iso(BASE + 10_000),
      current_level: 'FINE',
      manual_required: false,
      recovery_failure_count: 0,
      next_check_at: null,
      recovery_block_reason: null,
      ...change,
    },
  }
}

interface Call {
  kind: 'preview' | 'apply' | 'status' | 'recheck'
  context: string | null
  source: string
  id: string | null
  signal: AbortSignal
  resolve: (response: unknown) => void
  reject: (error: Error) => void
}

class Peer implements LogDebugClient {
  calls: Call[] = []

  private pending<T>(
    kind: Call['kind'],
    context: string | null,
    source: string,
    id: string | null,
    signal: AbortSignal,
  ): Promise<LogDebugResponse<T>> {
    return new Promise((resolve, reject) => {
      this.calls.push({
        kind,
        context,
        source,
        id,
        signal,
        resolve: (response) => resolve(response as LogDebugResponse<T>),
        reject,
      })
    })
  }

  preview: LogDebugClient['preview'] = (context, source, signal) =>
    this.pending<LogDebugPreview>('preview', context, source, null, signal)
  apply: LogDebugClient['apply'] = (context, id, source, signal) =>
    this.pending<LogDebugStatus>('apply', context, source, id, signal)
  status: LogDebugClient['status'] = (id, source, signal) =>
    this.pending<LogDebugStatus>('status', null, source, id, signal)
  recheck: LogDebugClient['recheck'] = (context, id, source, signal) =>
    this.pending<LogDebugStatus>('recheck', context, source, id, signal)
}

test('double click consumes the reviewed preview once and unknown failures retain an inspectable action', async () => {
  const api = new Peer()
  const selected: string[] = []
  const controller = new LogDebugController('account-one', 'Portal', (id) => selected.push(id), {
    api,
    now: () => BASE,
  })
  const reading = controller.preview()
  await controller.apply()
  assert.deepEqual(
    api.calls.map((call) => call.kind),
    ['preview'],
  )
  api.calls[0].resolve(preview())
  await reading
  assert.deepEqual(selected, [A])
  const applying = controller.apply()
  const duplicate = controller.apply()
  assert.equal(controller.getSnapshot().preview, null)
  assert.equal(controller.getSnapshot().applyAttempted, true)
  assert.deepEqual(
    api.calls.map((call) => call.kind),
    ['preview', 'apply'],
  )
  const unknown = new Error(
    'The native attempt requires a fresh recheck; its outcome is not confirmed.',
  )
  api.calls[1].reject(unknown)
  await Promise.all([applying, duplicate])
  assert.equal(controller.getSnapshot().error, unknown)
  assert.equal(controller.getSnapshot().actionId, A)
  assert.equal(controller.getSnapshot().applyAttempted, true)
  await controller.apply()
  assert.equal(api.calls.length, 2)
  const saved = controller.refresh()
  assert.equal(api.calls[2].kind, 'status')
  api.calls[2].resolve(
    status(A, 'Portal', {
      state: 'needs_recheck',
      original_attempt: 'unknown',
      current_level: null,
      evidence_code: null,
      evidence_at: null,
      manual_required: true,
    }),
  )
  await saved
  assert.equal(controller.getSnapshot().statusKind, 'saved')
  assert.equal(controller.getSnapshot().status?.data.original_attempt, 'unknown')
  await controller.apply()
  assert.equal(api.calls.length, 3)
  controller.dispose()
})

test('expired preview cannot dispatch and an explicit new preview is required', async () => {
  const api = new Peer()
  let now = BASE
  const controller = new LogDebugController('account-one', 'Portal', () => undefined, {
    api,
    now: () => now,
  })
  const reading = controller.preview()
  api.calls[0].resolve(preview())
  await reading
  now = BASE + 120_000
  await controller.apply()
  assert.equal(api.calls.length, 1)
  assert.equal(controller.getSnapshot().preview, null)
  assert.equal(controller.getSnapshot().applyAttempted, false)
  assert.match(controller.getSnapshot().error?.message ?? '', /expired/)
  controller.dispose()
})

test('reopening reads saved state once, never reconstructs write consent, and fresh recheck remains explicit', async () => {
  const api = new Peer()
  const controller = new LogDebugController(
    'account-one',
    'hosting',
    () => assert.fail('Opening must not change the URL'),
    { api, now: () => BASE },
  )
  const opening = controller.open(A)
  assert.deepEqual(
    api.calls.map((call) => call.kind),
    ['status'],
  )
  api.calls[0].resolve(status(A, 'hosting'))
  await opening
  const stable = controller.getSnapshot()
  assert.equal(controller.getSnapshot(), stable)
  assert.equal(controller.getSnapshot().statusKind, 'saved')
  await controller.open(A)
  await controller.apply()
  assert.equal(api.calls.length, 1)
  assert.equal(controller.getSnapshot().preview, null)
  const rechecking = controller.recheck()
  assert.equal(api.calls[1].kind, 'recheck')
  assert.equal(api.calls[1].context, 'account-one')
  assert.equal(api.calls[1].source, 'hosting')
  api.calls[1].resolve({ ...status(A, 'hosting'), traceId: 'd'.repeat(32) })
  await rechecking
  assert.equal(controller.getSnapshot().statusKind, 'fresh')
  assert.equal(controller.getSnapshot().status?.traceId, 'd'.repeat(32))
  assert.equal(
    api.calls.some((call) => call.kind === 'preview' || call.kind === 'apply'),
    false,
  )
  controller.dispose()
})

test('URL selection changes abort the previous read and ignore its late success or failure', async () => {
  const api = new Peer()
  const controller = new LogDebugController('account-one', 'Portal', () => undefined, { api })
  const old = controller.open(A)
  const current = controller.open(B)
  assert.equal(api.calls[0].signal.aborted, true)
  assert.equal(controller.getSnapshot().actionId, B)
  assert.equal(controller.getSnapshot().status, null)
  api.calls[0].resolve(status())
  await old
  assert.equal(controller.getSnapshot().status, null)
  assert.equal(controller.getSnapshot().busy, 'status')
  api.calls[1].resolve(status(B))
  await current
  assert.equal(controller.getSnapshot().status?.data.id, B)
  const prior = controller.refresh()
  const replacement = controller.open(A)
  api.calls[2].reject(new Error('A late failure of the old action'))
  await prior
  assert.equal(controller.getSnapshot().error, null)
  api.calls[3].resolve(status())
  await replacement
  assert.equal(controller.getSnapshot().status?.data.id, A)
  controller.dispose()
})

test('wrong-source or wrong-ID responses cannot publish evidence or enable an edit', async () => {
  const api = new Peer()
  const selected: string[] = []
  const controller = new LogDebugController('account-one', 'Portal', (id) => selected.push(id), {
    api,
    now: () => BASE,
  })
  const reading = controller.preview()
  api.calls[0].resolve(preview(A, 'hosting'))
  await reading
  assert.equal(controller.getSnapshot().preview, null)
  assert.equal(controller.getSnapshot().actionId, '')
  assert.deepEqual(selected, [])
  assert.match(controller.getSnapshot().error?.message ?? '', /different logging action/)
  const valid = controller.preview()
  api.calls[1].resolve(preview())
  await valid
  const applying = controller.apply()
  api.calls[2].resolve(status(B))
  await applying
  assert.equal(controller.getSnapshot().status, null)
  assert.equal(controller.getSnapshot().actionId, A)
  assert.equal(controller.getSnapshot().applyAttempted, true)
  await controller.apply()
  assert.equal(api.calls.length, 3)
  controller.dispose()
})

test('every owned request is aborted on disposal and late completions cannot publish', async () => {
  for (const kind of ['preview', 'apply', 'status', 'recheck'] as const) {
    const api = new Peer()
    const selected: string[] = []
    const controller = new LogDebugController('account-one', 'Portal', (id) => selected.push(id), {
      api,
      now: () => BASE,
    })
    let changes = 0
    controller.subscribe(() => changes++)
    let pending: Promise<void>
    if (kind === 'preview') pending = controller.preview()
    else {
      const reading = controller.preview()
      api.calls[0].resolve(preview())
      await reading
      pending =
        kind === 'apply'
          ? controller.apply()
          : kind === 'status'
            ? controller.refresh()
            : controller.recheck()
    }
    const call = api.calls.at(-1)!
    const before = changes
    const ids = [...selected]
    controller.dispose()
    assert.equal(call.signal.aborted, true)
    assert.equal(controller.getSnapshot(), emptyLogDebugSnapshot)
    call.resolve(kind === 'preview' ? preview() : status())
    await pending
    assert.equal(changes, before)
    assert.deepEqual(selected, ids)
    await controller.preview()
    await controller.apply()
    assert.equal(api.calls.at(-1), call)
  }
})

test('account/source replacement retains only the new scope even when an old peer ignores abort', async () => {
  const api = new Peer()
  const old = new LogDebugController(
    'account-one',
    'Portal',
    () => assert.fail('Disposed callback'),
    { api, now: () => BASE },
  )
  const oldRead = old.preview()
  old.dispose()
  const selected: string[] = []
  const current = new LogDebugController('account-two', 'hosting', (id) => selected.push(id), {
    api,
    now: () => BASE,
  })
  const newRead = current.preview()
  assert.equal(api.calls[0].signal.aborted, true)
  assert.equal(api.calls[1].context, 'account-two')
  assert.equal(api.calls[1].source, 'hosting')
  api.calls[0].resolve(preview())
  await oldRead
  assert.equal(current.getSnapshot().preview, null)
  api.calls[1].resolve(preview(B, 'hosting'))
  await newRead
  assert.equal(current.getSnapshot().preview?.data.source, 'hosting')
  assert.deepEqual(selected, [B])
  assert.equal(old.getSnapshot(), emptyLogDebugSnapshot)
  current.dispose()
})

test('selection changes during notification cannot publish an old preview into the URL', async () => {
  const api = new Peer()
  const selected: string[] = []
  const controller = new LogDebugController('account-one', 'Portal', (id) => selected.push(id), {
    api,
    now: () => BASE,
  })
  let opening: Promise<void> | undefined
  controller.subscribe(() => {
    if (controller.getSnapshot().preview?.data.id === A) opening = controller.open(B)
  })
  const reading = controller.preview()
  api.calls[0].resolve(preview())
  await reading
  assert.deepEqual(selected, [])
  assert.equal(controller.getSnapshot().actionId, B)
  api.calls[1].resolve(status(B))
  await opening
  assert.equal(controller.getSnapshot().status?.data.id, B)
  controller.dispose()
})

test('invalid context, source or saved reference never creates a request', async () => {
  const api = new Peer()
  for (const [context, source] of [
    ['', 'Portal'],
    ['account-one', 'https://other.example'],
  ]) {
    const controller = new LogDebugController(context, source, () => undefined, { api })
    await controller.preview()
    assert.ok(controller.getSnapshot().error)
    controller.dispose()
  }
  const controller = new LogDebugController('account-one', 'Portal', () => undefined, { api })
  await controller.open('not-an-action')
  assert.ok(controller.getSnapshot().error)
  assert.equal(controller.getSnapshot().actionId, '')
  assert.equal(api.calls.length, 0)
  controller.dispose()
})

test('lifecycle setup after disposal reopens saved evidence without restoring consent or old completions', async () => {
  const api = new Peer()
  const selected: string[] = []
  const controller = new LogDebugController('account-one', 'Portal', (id) => selected.push(id), {
    api,
    now: () => BASE,
  })
  const reading = controller.preview()
  api.calls[0].resolve(preview())
  await reading
  const oldApply = controller.apply()
  controller.dispose()
  assert.equal(api.calls[1].signal.aborted, true)
  controller.activate()
  assert.equal(controller.getSnapshot(), emptyLogDebugSnapshot)
  await controller.apply()
  assert.equal(api.calls.length, 2)
  const reopening = controller.open(A)
  assert.equal(api.calls[2].kind, 'status')
  api.calls[1].resolve(status())
  await oldApply
  assert.equal(controller.getSnapshot().status, null)
  assert.equal(controller.getSnapshot().busy, 'status')
  api.calls[2].resolve(
    status(A, 'Portal', {
      state: 'needs_recheck',
      original_attempt: 'unknown',
      evidence_code: null,
      evidence_at: null,
      current_level: null,
      manual_required: true,
    }),
  )
  await reopening
  assert.equal(controller.getSnapshot().statusKind, 'saved')
  assert.equal(controller.getSnapshot().preview, null)
  await controller.apply()
  assert.deepEqual(
    api.calls.map((call) => call.kind),
    ['preview', 'apply', 'status'],
  )
  assert.deepEqual(selected, [A])
  controller.dispose()
})

test('updating the URL callback preserves the reviewed preview and uses the latest callback', async () => {
  const api = new Peer()
  const original: string[] = []
  const updated: string[] = []
  const controller = new LogDebugController('account-one', 'Portal', (id) => original.push(id), {
    api,
    now: () => BASE,
  })
  const reading = controller.preview()
  api.calls[0].resolve(preview())
  await reading
  const reviewed = controller.getSnapshot()
  controller.updateCallback((id) => updated.push(id))
  assert.equal(controller.getSnapshot(), reviewed)
  assert.equal(controller.getSnapshot().applyAttempted, false)
  assert.equal(api.calls.length, 1)
  const applying = controller.apply()
  assert.equal(api.calls[1].kind, 'apply')
  assert.equal(api.calls[1].id, A)
  api.calls[1].resolve(status())
  await applying
  const next = controller.preview()
  api.calls[2].resolve(preview(B))
  await next
  assert.deepEqual(original, [A])
  assert.deepEqual(updated, [B])
  controller.dispose()
})

test('retired source selection opens and refreshes the actual saved GET without any native control requests', async (t) => {
  const source = 'retired-server'
  const view = selectLoggingView(
    ['Portal'],
    'Portal',
    new URLSearchParams({ loggingAction: A, loggingSource: source }),
  )
  const calls: { path: string; options: RequestInit }[] = []
  t.mock.method(globalThis, 'fetch', async (path: string, options: RequestInit) => {
    calls.push({ path, options })
    return Response.json(status(A, source).data)
  })
  const controller = new LogDebugController(
    'account-one',
    view.source,
    () => assert.fail('Saved reads do not change selection'),
    {
      readOnly: view.readOnly,
    },
  )
  await controller.open(view.actionId)
  assert.equal(controller.getSnapshot().status?.data.source, source)
  assert.equal(controller.getSnapshot().statusKind, 'saved')
  assert.equal(view.settingsSource, 'Portal')
  assert.equal(view.readOnly, true)
  await controller.preview()
  await controller.apply()
  await controller.recheck()
  assert.match(controller.getSnapshot().error?.message ?? '', /Only saved status can be read/)
  assert.equal(calls.length, 1)
  await controller.refresh()
  assert.equal(calls.length, 2)
  assert.equal(controller.getSnapshot().error, null)
  for (const call of calls) {
    assert.equal(call.path, `/api/monitoring/log-debug/${A}`)
    assert.equal(call.options.method, 'GET')
    assert.equal(call.options.body, undefined)
    assert.equal(call.options.cache, 'no-store')
    assert.equal(new Headers(call.options.headers).get('X-CSRF-Token'), null)
  }
  controller.dispose()
})

test('changing the same source to saved-only authority disposes pending consent and rejects stale mutators', async () => {
  const api = new Peer()
  const old = new LogDebugController(
    'account-one',
    'hosting',
    () => assert.fail('Disposed preview callback'),
    { api, now: () => BASE },
  )
  const oldReading = old.preview()
  const stalePreview = old.preview
  const staleApply = old.apply
  const staleRecheck = old.recheck
  old.dispose()
  const current = new LogDebugController('account-one', 'hosting', () => undefined, {
    api,
    readOnly: true,
  })
  const opening = current.open(A)
  assert.equal(api.calls[0].signal.aborted, true)
  api.calls[0].resolve(preview(A, 'hosting'))
  await oldReading
  await stalePreview()
  await staleApply()
  await staleRecheck()
  assert.equal(old.getSnapshot(), emptyLogDebugSnapshot)
  api.calls[1].resolve(
    status(A, 'hosting', {
      state: 'needs_recheck',
      original_attempt: 'unknown',
      evidence_code: null,
      evidence_at: null,
      current_level: null,
      manual_required: true,
    }),
  )
  await opening
  await current.preview()
  await current.apply()
  await current.recheck()
  assert.deepEqual(
    api.calls.map((call) => call.kind),
    ['preview', 'status'],
  )
  assert.equal(current.getSnapshot().status?.data.original_attempt, 'unknown')
  assert.equal(current.getSnapshot().preview, null)
  assert.equal(current.getSnapshot().applyAttempted, false)
  current.dispose()
})

test('invalid saved URL pairs cannot fall back into requests for a different current source', async () => {
  const api = new Peer()
  for (const query of [
    `loggingAction=${A}`,
    `loggingAction=${A}&loggingSource=hosting&loggingSource=Portal`,
    `loggingAction=invalid&loggingSource=hosting`,
    `loggingAction=${A}&loggingSource=https%3A%2F%2Foutside.invalid`,
  ]) {
    const view = selectLoggingView(['Portal', 'hosting'], 'Portal', new URLSearchParams(query))
    const controller = new LogDebugController('account-one', view.source, () => undefined, {
      api,
      readOnly: view.readOnly,
    })
    await controller.open(view.actionId)
    await controller.preview()
    await controller.apply()
    await controller.recheck()
    assert.equal(controller.getSnapshot().actionId, '')
    assert.equal(api.calls.length, 0)
    controller.dispose()
  }
})
