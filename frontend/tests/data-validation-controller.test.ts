import assert from 'node:assert/strict'
import { test } from 'node:test'
import type {
  DataValidationOptions,
  DataValidationPreview,
  DataValidationRequest,
  DataValidationResponse,
  DataValidationStatus,
} from '../src/api/data-validation.ts'
import {
  DataValidationController,
  type DataValidationClient,
} from '../src/features/inventory/data-validation-controller.ts'

const id = 'a'.repeat(32)
const other = 'c'.repeat(32)
const all: DataValidationRequest = { operation: 'validate_all', source: 'hosting', selector: null }
const machine: DataValidationRequest = {
  operation: 'machine',
  source: 'hosting',
  selector: 'graph',
}

function preview(
  request = all,
  expires = '2999-01-01T00:00:00Z',
): DataValidationResponse<DataValidationPreview> {
  return {
    traceId: null,
    data: {
      id: request === all ? id : other,
      operation: request.operation,
      source: request.source,
      selector: request.selector,
      kind: request.selector ? 'graph' : null,
      source_label: 'Hosting Server',
      selector_label: request.selector ? 'Graph store' : null,
      native_request: 'One POST.',
      scope: 'Reported.',
      single_attempt: true,
      automatic_retry: false,
      request_timeout_seconds: 60,
      wait_limit_seconds: 150,
      captured_at: '2026-10-21T12:00:00Z',
      created_at: '2026-10-21T12:00:00Z',
      expires_at: expires,
    },
  }
}

function status(
  identifier = id,
  changes: Partial<DataValidationStatus> = {},
): DataValidationResponse<DataValidationStatus> {
  return {
    traceId: null,
    data: {
      id: identifier,
      operation: 'validate_all',
      source: 'hosting',
      selector: null,
      kind: null,
      ...changes,
    } as DataValidationStatus,
  }
}

const options: DataValidationOptions = { enabled: true, servers: [], machines: [] }

function fake(overrides: Partial<DataValidationClient> = {}) {
  const calls: string[] = []
  const api: DataValidationClient = {
    options: async () => {
      calls.push('options')
      return { traceId: null, data: options }
    },
    history: async () => {
      calls.push('history')
      return { traceId: null, data: [] }
    },
    status: async (identifier) => {
      calls.push(`status:${identifier}`)
      return status(identifier)
    },
    preview: async (_, request) => {
      calls.push(`preview:${request.operation}`)
      return preview(request)
    },
    apply: async (_, previewed) => {
      calls.push(`apply:${previewed.id}`)
      return status(previewed.id)
    },
    ...overrides,
  }
  return { api, calls }
}

test('loading reads only configuration and saved history and is shared by concurrent callers', async () => {
  const { api, calls } = fake()
  const controller = new DataValidationController('ctx', () => undefined, { api })
  await Promise.all([controller.load(), controller.load()])
  assert.deepEqual(calls, ['options', 'history'])
  assert.deepEqual(controller.getSnapshot().history, [])
})

test('opening a saved URL during the first load never aborts hydration', async () => {
  let release: () => void = () => undefined
  const { api, calls } = fake({
    options: async () => {
      calls.push('options')
      await new Promise<void>((resolve) => (release = resolve))
      return { traceId: null, data: options }
    },
  })
  const controller = new DataValidationController('ctx', () => undefined, { api })
  const loading = controller.load()
  const opened = controller.open(id)
  release()
  await Promise.all([loading, opened])
  assert.equal(controller.getSnapshot().options, options)
  assert.deepEqual(controller.getSnapshot().history, [])
  assert.equal(controller.getSnapshot().status?.data.id, id)
})

test('refreshing configuration withholds an older pending preview and its consent', async () => {
  let release: (value: DataValidationResponse<DataValidationPreview>) => void = () => undefined
  let signal: AbortSignal | undefined
  let currentOptions = options
  const { api, calls } = fake({
    options: async () => ({ traceId: null, data: currentOptions }),
    preview: (_, _request, received) => {
      signal = received
      return new Promise((resolve) => (release = resolve))
    },
  })
  const controller = new DataValidationController('ctx', () => undefined, { api })
  await controller.load()
  const pending = controller.preview(all)
  currentOptions = { enabled: false, servers: [], machines: [] }
  await controller.load()
  release(preview())
  await pending
  await controller.apply()
  assert.equal(signal?.aborted, true)
  assert.equal(controller.getSnapshot().preview, null)
  assert.equal(controller.getSnapshot().options?.enabled, false)
  assert.ok(!calls.some((call) => call.startsWith('apply')))
})

test('configuration refresh drops an existing preview and blocks a new one until it finishes', async () => {
  let release: () => void = () => undefined
  let hold = false
  const { api, calls } = fake({
    options: async () => {
      if (hold) await new Promise<void>((resolve) => (release = resolve))
      return { traceId: null, data: options }
    },
  })
  const controller = new DataValidationController('ctx', () => undefined, { api })
  await controller.load()
  await controller.preview(all)
  hold = true
  const loading = controller.load()
  await controller.preview(machine)
  const consentDuringRefresh = controller.getSnapshot().preview
  const applying = controller.apply()
  release()
  await Promise.all([loading, applying])
  assert.equal(consentDuringRefresh, null)
  assert.equal(calls.filter((call) => call.startsWith('preview')).length, 1)
  assert.ok(!calls.some((call) => call.startsWith('apply')))
})

test('apply consumes consent synchronously; a double click and an error never permit a second request', async () => {
  let fail = true
  const { api, calls } = fake({
    apply: async (_, previewed) => {
      calls.push(`apply:${previewed.id}`)
      if (fail) throw new Error('network')
      return status(previewed.id)
    },
  })
  const controller = new DataValidationController('ctx', () => undefined, { api })
  await controller.preview(all)
  const first = controller.apply()
  const second = controller.apply()
  assert.equal(controller.getSnapshot().applyAttempted, true)
  await Promise.all([first, second])
  assert.equal(calls.filter((call) => call.startsWith('apply')).length, 1)
  assert.equal(controller.getSnapshot().error?.message, 'network')
  fail = false
  await controller.apply()
  assert.equal(calls.filter((call) => call.startsWith('apply')).length, 1)
  assert.equal(controller.getSnapshot().preview, null)
})

test('a completed apply makes the new saved run discoverable by reloading private history', async () => {
  const { api, calls } = fake()
  const controller = new DataValidationController('ctx', () => undefined, { api })
  await controller.preview(all)
  await controller.apply()
  assert.deepEqual(calls, ['preview:validate_all', `apply:${id}`, 'options', 'history'])
})

const tick = () => new Promise<void>((resolve) => setImmediate(resolve))

function heldApply() {
  const held: {
    release: (value: DataValidationResponse<DataValidationStatus>) => void
    signal?: AbortSignal
  } = { release: () => undefined }
  const { api, calls } = fake({
    apply: (_, previewed, received) => {
      calls.push(`apply:${previewed.id}`)
      held.signal = received
      return new Promise((resolve) => (held.release = resolve))
    },
  })
  return { api, calls, held }
}

test('navigation during apply never aborts it or clears its consumed consent and uncertainty', async () => {
  const { api, calls, held } = heldApply()
  const controller = new DataValidationController('ctx', () => undefined, { api })
  await controller.preview(all)
  const applying = controller.apply()
  // Browser Back/Forward still reaches open(); the latest request returns to the current ID.
  await controller.open(other)
  await controller.open('')
  await controller.open('not-a-reference')
  await controller.open(id)
  const during = controller.getSnapshot()
  assert.equal(held.signal?.aborted, false)
  assert.deepEqual([during.busy, during.applyAttempted, during.actionId], ['apply', true, id])
  held.release(status(id))
  await applying
  assert.equal(controller.getSnapshot().status?.data.id, id)
  assert.ok(!calls.some((call) => call.startsWith('status')))
  await controller.apply()
  assert.equal(calls.filter((call) => call.startsWith('apply')).length, 1)
})

test('only the latest saved reference requested during apply opens after it finishes', async () => {
  const { api, calls, held } = heldApply()
  const actions: string[] = []
  const controller = new DataValidationController('ctx', (value) => actions.push(value), { api })
  await controller.preview(all)
  const applying = controller.apply()
  await controller.open('')
  await controller.open(other)
  assert.equal(controller.getSnapshot().applyAttempted, true)
  held.release(status(id))
  await applying
  assert.equal(controller.getSnapshot().actionId, other)
  assert.equal(controller.getSnapshot().status?.data.id, other)
  assert.deepEqual(
    calls.filter((call) => call.startsWith('status')),
    [`status:${other}`],
  )
  assert.equal(calls.filter((call) => call.startsWith('apply')).length, 1)
})

test('disposal during apply still aborts it and drops a deferred saved reference', async () => {
  const { api, calls, held } = heldApply()
  const controller = new DataValidationController('ctx', () => undefined, { api })
  await controller.preview(all)
  const applying = controller.apply()
  await controller.open(other)
  controller.dispose()
  assert.equal(held.signal?.aborted, true)
  held.release(status(id))
  await applying
  assert.ok(!calls.some((call) => call.startsWith('status')))
  assert.equal(controller.getSnapshot().status, null)
})

test('a history load issued during apply is followed by a fresh hydration that knows the new run', async () => {
  let releaseApply: (value: DataValidationResponse<DataValidationStatus>) => void = () => undefined
  let releaseStale: () => void = () => undefined
  let reads = 0
  const { api } = fake({
    history: async () => {
      reads += 1
      if (reads === 1) {
        // Issued before the claim: it cannot know the new run.
        await new Promise<void>((resolve) => (releaseStale = resolve))
        return { traceId: null, data: [] }
      }
      return { traceId: null, data: [status(id).data] }
    },
    apply: () => new Promise((resolve) => (releaseApply = resolve)),
  })
  const controller = new DataValidationController('ctx', () => undefined, { api })
  await controller.preview(all)
  const applying = controller.apply()
  const loading = controller.load()
  assert.equal(controller.getSnapshot().busy, 'apply')
  await tick()
  releaseApply(status(id))
  await tick()
  releaseStale()
  await Promise.all([applying, loading])
  assert.deepEqual(
    controller.getSnapshot().history?.map((item) => item.id),
    [id],
  )
  assert.equal(controller.getSnapshot().status?.data.id, id)
})

test('changing the target drops the old preview, its consent and pending preview work at once', async () => {
  let release: (value: DataValidationResponse<DataValidationPreview>) => void = () => undefined
  let signal: AbortSignal | undefined
  const actions: string[] = []
  const { api, calls } = fake({
    preview: (_, request, received) => {
      calls.push(`preview:${request.operation}`)
      signal = received
      return request === machine
        ? new Promise((resolve) => (release = resolve))
        : Promise.resolve(preview(request))
    },
  })
  const controller = new DataValidationController('ctx', (value) => actions.push(value), { api })
  await controller.preview(all)
  assert.equal(controller.getSnapshot().preview?.data.id, id)
  controller.retarget()
  assert.equal(controller.getSnapshot().preview, null)
  assert.deepEqual(actions, [id, ''])
  await controller.apply()
  assert.ok(!calls.some((call) => call.startsWith('apply')))

  const late = controller.preview(machine)
  controller.retarget()
  assert.equal(signal?.aborted, true)
  release(preview(machine))
  await late
  assert.equal(controller.getSnapshot().preview, null)
  assert.equal(controller.getSnapshot().busy, null)
})

test('reading saved status drops an open preview and its consent', async () => {
  const { api, calls } = fake()
  const controller = new DataValidationController('ctx', () => undefined, { api })
  await controller.preview(all)
  await controller.refresh()
  assert.equal(controller.getSnapshot().preview, null)
  await controller.apply()
  assert.ok(!calls.some((call) => call.startsWith('apply')))
})

test('an apply result must describe the previewed operation, source, selector and kind', async () => {
  const { api } = fake({
    apply: async (_, previewed) => status(previewed.id, { kind: 'object', operation: 'machine' }),
  })
  const controller = new DataValidationController('ctx', () => undefined, { api })
  await controller.preview(machine)
  await controller.apply()
  assert.equal(controller.getSnapshot().status, null)
  assert.match(controller.getSnapshot().error?.message ?? '', /different validation/)
})

test('an expired preview never sends', async () => {
  const { api, calls } = fake({ preview: async () => preview(all, '2026-10-21T12:02:00Z') })
  const controller = new DataValidationController('ctx', () => undefined, {
    api,
    now: () => Date.parse('2026-10-21T12:03:00Z'),
  })
  await controller.preview(all)
  await controller.apply()
  assert.ok(!calls.some((call) => call.startsWith('apply')))
  assert.match(controller.getSnapshot().error?.message ?? '', /expired/)
})

test('saved references are validated before any fetch and never restore consent', async () => {
  const { api, calls } = fake()
  const controller = new DataValidationController('ctx', () => undefined, { api })
  await controller.open(`${id}\n`)
  await controller.open(42 as never)
  await controller.preview({ ...all, source: ['hosting'] } as never)
  assert.deepEqual(calls, [])
  await controller.open(id)
  await controller.apply()
  assert.deepEqual(calls, [`status:${id}`])
  assert.match(controller.getSnapshot().error?.message ?? '', /new preview/)
})

test('navigation and disposal withhold late results and abort the request', async () => {
  let release: (value: DataValidationResponse<DataValidationStatus>) => void = () => undefined
  let signal: AbortSignal | undefined
  const { api } = fake({
    status: (identifier, received) => {
      signal = received
      return identifier === id
        ? new Promise((resolve) => (release = resolve))
        : Promise.resolve(status(identifier))
    },
  })
  const controller = new DataValidationController('ctx', () => undefined, { api })
  const late = controller.open(id)
  await controller.open(other)
  release(status(id))
  await late
  assert.equal(controller.getSnapshot().status?.data.id, other)

  const disposed = new DataValidationController('ctx', () => undefined, {
    api: fake({
      status: (_, received) => {
        signal = received
        return new Promise<never>(() => undefined)
      },
    }).api,
  })
  void disposed.open(id)
  disposed.dispose()
  assert.equal(signal?.aborted, true)
  assert.equal(disposed.getSnapshot().actionId, '')
})
