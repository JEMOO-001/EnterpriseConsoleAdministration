import assert from 'node:assert/strict'
import { test } from 'node:test'
import { setImmediate } from 'node:timers/promises'
import {
  archiveCounts,
  archiveState,
  archivePreview,
  archiveResult,
  archiveAttempt,
  archiveHistory,
  archiveRequests,
  candidatePage,
  checkedArchive,
} from '../src/api/notice-archive-contract.ts'
import type { NoticeFamily } from '../src/api/notice-archive-contract.ts'
import { NoticeArchivesController } from '../src/features/alerts/notice-archives-controller.ts'
import { noticeArchivesApi } from '../src/api/notice-archives.ts'
import {
  jobNoticePreview,
  jobPolicy,
  jobMaintenancePreview,
} from '../src/api/job-notice-contract.ts'
import { certPreview, certPolicy } from '../src/api/certificate-notice-contract.ts'
import { ConsoleReadError } from '../src/api/session-read.ts'
import { JobNoticesController } from '../src/features/alerts/job-notices-controller.ts'
import { CertificateNoticesController } from '../src/features/alerts/certificate-notices-controller.ts'
import { jobNoticesApi } from '../src/api/job-notices.ts'
import { certificateNoticesApi } from '../src/api/certificate-notices.ts'

const stamp = '2026-10-25T00:00:00Z',
  savedAt = '2026-10-25T00:00:01Z',
  created = '2026-10-25T00:00:02Z',
  changed = '2026-10-25T00:00:03Z',
  expires = '2026-10-25T00:02:02Z'
const job = {
  id: 'b'.repeat(32),
  kind: 'portal_health' as const,
  attempt: 1,
  created_at: stamp,
  started_at: stamp,
  finished_at: stamp,
  trace_id: null,
  trace_evidence: 'missing' as const,
}
const jobNotice = jobNoticePreview({
  id: 'a'.repeat(32),
  job,
  maintenance_revision: 0,
  maintenance_window_id: null,
  suppressed: false,
  created_at: stamp,
  expires_at: '2026-10-25T00:02:00Z',
  state: 'applied',
  result: {
    id: 'a'.repeat(32),
    job,
    evaluated_at: savedAt,
    maintenance_revision: 0,
    maintenance_window_id: null,
    suppressed: false,
    inbox: true,
  },
})
const source = {
  job_id: 'b'.repeat(32),
  snapshot_id: 'c'.repeat(32),
  collected_at: '2026-10-24T23:59:59Z',
  evidence: {
    target: 'edge',
    observed_at: stamp,
    valid_from: '2026-10-24T00:00:00Z',
    valid_until: '2026-10-31T00:00:00Z',
    band: 'critical',
  },
  threshold: 'critical',
}
const certNotice = certPreview({
  id: 'a'.repeat(32),
  revision: 0,
  source,
  maintenance_revision: 0,
  maintenance_window_id: null,
  suppressed: false,
  created_at: stamp,
  expires_at: '2026-10-25T00:02:00Z',
  state: 'applied',
  result: {
    id: 'a'.repeat(32),
    revision: 1,
    source,
    evaluated_at: savedAt,
    maintenance_revision: 0,
    maintenance_window_id: null,
    suppressed: false,
    inbox: true,
  },
})
function fixtures(scope: NoticeFamily = 'job') {
  const counts = archiveCounts(
    {
      family: scope,
      notice_count: 1,
      recent_count: 1,
      archived_count: 0,
      last_changed_at: savedAt,
    },
    scope,
  )
  const status = archiveState({ ...counts, checked_at: created }, scope)
  const record = scope === 'job' ? jobNotice : certNotice
  const original = archivePreview(
    {
      id: 'd'.repeat(32),
      family: scope,
      before: counts,
      records: [record],
      created_at: created,
      expires_at: expires,
      state: 'preview',
      result: null,
    },
    scope,
  )
  const result = archiveResult(
    {
      id: original.id,
      family: scope,
      notice_ids: [record.id],
      changed_at: changed,
      after: { ...counts, recent_count: 0, archived_count: 1, last_changed_at: changed },
    },
    scope,
  )
  const positive = archivePreview({ ...original, state: 'applied', result }, scope)
  const unknown = archiveAttempt(
    {
      id: original.id,
      family: scope,
      requested_at: created,
      proposal: original,
      outcome: null,
      limited: false,
    },
    scope,
  )
  const page = {
    family: scope,
    view: 'recent' as const,
    records: [record],
    start: 0,
    next_start: -1,
    limited: false,
    checked_at: created,
  }
  return { counts, status, record, original, result, positive, unknown, page }
}
const f = fixtures()

test('archive projections bind both notice namespaces, full snapshots, exact times and count transitions', () => {
  for (const scope of ['job', 'certificate'] as const) {
    const row = fixtures(scope)
    assert.equal(
      archivePreview({ ...row.positive, private: 'marker' }, scope).result!.after.archived_count,
      1,
    )
    assert.doesNotMatch(
      JSON.stringify(archivePreview({ ...row.positive, private: 'marker' }, scope)),
      /marker|private/,
    )
    for (const patch of [
      { family: scope === 'job' ? 'certificate' : 'job' },
      { records: [] },
      { records: [row.record, row.record] },
      { expires_at: '2026-10-25T00:02:02.000001Z' },
      { before: { ...row.counts, archived_count: 1000, notice_count: 1001 } },
      { state: 'applied', result: { ...row.result, notice_ids: ['f'.repeat(32)] } },
      {
        state: 'applied',
        result: {
          ...row.result,
          changed_at: expires,
          after: { ...row.result.after, last_changed_at: expires },
        },
      },
      {
        state: 'applied',
        result: { ...row.result, after: { ...row.result.after, recent_count: 1 } },
      },
    ])
      assert.throws(
        () => archivePreview({ ...row.original, ...patch }, scope),
        /bounded private record/,
      )
    assert.throws(() => checkedArchive(row.original, row.positive), /bounded private record/)
    assert.throws(
      () => archiveAttempt({ ...row.unknown, requested_at: expires }, scope),
      /bounded private record/,
    )
    assert.throws(
      () => archiveAttempt({ ...row.unknown, outcome: row.positive, limited: true }, scope),
      /bounded private record/,
    )
  }
})

test('archive pages preserve honest empty continuation and refuse wrong selection, future evidence and duplicates', () => {
  const empty = candidatePage(
    { ...f.page, records: [], limited: true, next_start: 20 },
    'job',
    'recent',
    0,
  )
  assert.equal(empty.next_start, 20)
  for (const patch of [
    { family: 'certificate' },
    { view: 'archived' },
    { start: 20 },
    { records: [jobNotice, jobNotice] },
    { records: [], limited: false, next_start: 20 },
    { checked_at: stamp },
    { next_start: 40 },
  ])
    assert.throws(
      () => candidatePage({ ...f.page, ...patch }, 'job', 'recent', 0),
      /bounded private record/,
    )
  const old = {
    family: 'job',
    records: [f.positive],
    start: 0,
    next_start: -1,
    limited: false,
    checked_at: changed,
  }
  assert.equal(archiveHistory(old, 'job', 0).records.length, 1)
  assert.throws(
    () => archiveHistory({ ...old, records: [f.original] }, 'job', 0),
    /bounded private record/,
  )
  const requests = { ...old, records: [f.unknown] }
  assert.equal(archiveRequests({ ...requests, start: 2480 }, 'job', 2480).start, 2480)
  assert.throws(
    () => archiveRequests({ ...requests, start: 2500 }, 'job', 2500),
    /bounded private record/,
  )
})

test('lifetime policy revisions grow after archive while recent capacity and legacy reply shapes remain coherent', () => {
  const maintenance = { revision: 0, scheduled_windows: 0, window: null, changed_at: null }
  const old = {
    kind: 'portal_health',
    probe: 'job_health',
    revision: 1,
    notice_count: 1,
    last_evaluation: jobNotice.result,
    maintenance,
    checked_at: created,
  }
  assert.deepEqual(jobPolicy(old, 'portal_health'), old)
  const grown = jobPolicy(
    {
      ...old,
      revision: 101,
      notice_count: 101,
      recent_notice_count: 100,
      archived_notice_count: 1,
    },
    'portal_health',
  )
  assert.equal(grown.revision, 101)
  assert.throws(
    () =>
      jobPolicy(
        { ...old, notice_count: 101, recent_notice_count: 100, archived_notice_count: 0 },
        'portal_health',
      ),
    /bounded private record/,
  )
  const certificate = certPolicy({
    probe: 'cert_expiry',
    revision: 101,
    recent_notice_count: 100,
    archived_notice_count: 1,
    last_evaluation: certNotice.result,
    maintenance,
    checked_at: created,
  })
  assert.equal(certificate.recent_notice_count, 100)
  assert.throws(() => certPolicy({ ...certificate, revision: 1101 }), /bounded private record/)
  const window = {
    id: 'e'.repeat(32),
    starts_at: created,
    ends_at: '2026-10-25T00:10:00Z',
    reason: 'planned_work',
    cancelled_at: null,
  }
  assert.equal(
    jobMaintenancePreview({
      id: window.id,
      probe: 'job_health',
      revision: 1002,
      maintenance_revision: 0,
      action: 'schedule',
      created_at: created,
      expires_at: expires,
      window,
      state: 'preview',
      result: null,
    }).revision,
    1002,
  )
})

test('archive controller has no mount read, consumes consent once and keeps failed receipts unknown until exact positive recovery', async () => {
  let writes = 0,
    reads = 0
  const controller = new NoticeArchivesController('account-a', {
    ...noticeArchivesApi,
    state: async () => {
      reads++
      return f.status
    },
    candidates: async () => f.page,
    preview: async () => f.original,
    apply: async () => {
      writes++
      throw new Error('lost reply')
    },
    receipt: async () => {
      throw new ConsoleReadError(404, 'missing')
    },
    record: async () => f.positive,
  })
  controller.activate()
  assert.equal(reads, 0)
  await controller.loadState()
  await controller.candidates()
  controller.toggle(jobNotice)
  await controller.preview()
  await controller.apply(false)
  assert.equal(writes, 0)
  await controller.apply(true)
  await controller.apply(true)
  controller.close()
  controller.chooseFamily('certificate')
  assert.equal(writes, 1)
  assert.equal(controller.snapshot().family, 'job')
  assert.equal(controller.snapshot().uncertain, true)
  await controller.receipt()
  assert.equal(controller.snapshot().uncertain, true)
  await controller.recover()
  assert.equal(controller.snapshot().action!.state, 'applied')
  assert.equal(controller.snapshot().uncertain, false)
  controller.restore(f.unknown)
  assert.equal(controller.snapshot().action!.state, 'applied')
  assert.equal(writes, 1)
})

test('changed selections and apply/receipt outcomes cannot replace an exact current archive or restore consent', async () => {
  let writes = 0,
    mode = 'changed'
  const controller = new NoticeArchivesController('account-a', {
    ...noticeArchivesApi,
    state: async () => f.status,
    candidates: async () => f.page,
    preview: async () => f.original,
    apply: async () => {
      writes++
      return { ...f.result, notice_ids: ['f'.repeat(32)] }
    },
    receipt: async () =>
      mode === 'changed'
        ? { ...f.positive, created_at: '2026-10-25T00:00:02.000001Z' }
        : f.positive,
  })
  await controller.loadState()
  await controller.candidates()
  controller.toggle(jobNotice)
  await controller.preview()
  await controller.apply(true)
  assert.equal(controller.snapshot().uncertain, true)
  await controller.receipt()
  assert.equal(controller.snapshot().uncertain, true)
  mode = 'good'
  await controller.receipt()
  assert.equal(controller.snapshot().uncertain, false)
  assert.equal(writes, 1)
  const stale = new NoticeArchivesController('account-a', {
    ...noticeArchivesApi,
    state: async () => f.status,
    candidates: async () => f.page,
    preview: async () => ({ ...f.original, records: [{ ...jobNotice, id: 'e'.repeat(32) }] }),
  })
  await stale.loadState()
  await stale.candidates()
  stale.toggle(jobNotice)
  await stale.preview()
  assert.equal(stale.snapshot().action, null)
})

test('manual original restoration sends nothing, retains current duties and abort disposal withholds late private reads', async () => {
  let reads = 0,
    release!: (value: typeof f.status) => void,
    signal!: AbortSignal
  const controller = new NoticeArchivesController('account-a', {
    ...noticeArchivesApi,
    state: async (_ctx, _family, observed) => {
      reads++
      signal = observed
      return new Promise((resolve) => {
        release = resolve
      })
    },
  })
  controller.restore(f.unknown)
  assert.equal(reads, 0)
  assert.equal(controller.snapshot().uncertain, true)
  const other = {
    ...f.unknown,
    id: 'e'.repeat(32),
    proposal: { ...f.original, id: 'e'.repeat(32) },
  }
  controller.restore(other)
  assert.equal(controller.snapshot().action!.id, f.original.id)
  const pending = controller.loadState()
  await setImmediate()
  controller.dispose()
  controller.activate()
  release(f.status)
  await pending
  assert.equal(signal.aborted, true)
  assert.equal(controller.snapshot().status, null)
  assert.equal(controller.snapshot().action, null)
})

test('archived owner space enables an explicit new notice preview at lifetime revision100 in both controllers', async () => {
  const maintenance = { revision: 0, scheduled_windows: 0, window: null, changed_at: null }
  const grownJob = jobPolicy(
    {
      kind: 'portal_health',
      probe: 'job_health',
      revision: 100,
      notice_count: 100,
      recent_notice_count: 99,
      archived_notice_count: 1,
      last_evaluation: jobNotice.result,
      maintenance,
      checked_at: created,
    },
    'portal_health',
  )
  let jobs = 0,
    certificates = 0
  const jobTicket = jobNoticePreview({ ...jobNotice, state: 'preview', result: null })
  const jobController = new JobNoticesController('account-a', {
    ...jobNoticesApi,
    policy: async () => grownJob,
    preview: async () => {
      jobs++
      return jobTicket
    },
  })
  jobController.select(job)
  await jobController.loadPolicy()
  await jobController.previewNotice()
  assert.equal(jobs, 1)
  const grownCert = certPolicy({
    probe: 'cert_expiry',
    revision: 100,
    recent_notice_count: 99,
    archived_notice_count: 1,
    last_evaluation: certNotice.result,
    maintenance,
    checked_at: created,
  })
  const certificateTicket = certPreview({
    ...certNotice,
    revision: 100,
    state: 'preview',
    result: null,
  })
  const certController = new CertificateNoticesController('account-a', {
    ...certificateNoticesApi,
    policy: async () => grownCert,
    preview: async () => {
      certificates++
      return certificateTicket
    },
  })
  certController.select(source.job_id, 'edge')
  await certController.loadPolicy()
  await certController.previewNotice()
  assert.equal(certificates, 1)
  assert.equal(certController.snapshot().action?.preview.revision, 100)
})

function windowFor(t: { after: (callback: () => void) => void }, events: string[]) {
  const old = Object.getOwnPropertyDescriptor(globalThis, 'window')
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
    if (old) Object.defineProperty(globalThis, 'window', old)
    else Reflect.deleteProperty(globalThis, 'window')
  })
}
test('actual archive API uses fixed routes, same-account CSRF, strict page bounds and no automatic resend', async (t) => {
  const events: string[] = [],
    calls: { path: string; options?: RequestInit }[] = []
  windowFor(t, events)
  t.mock.method(
    globalThis,
    'fetch',
    async (input: string | URL | Request, options?: RequestInit) => {
      const path = String(input)
      calls.push({ path, options })
      if (path === '/api/auth/session')
        return Response.json({
          state: 'authenticated',
          context_id: 'account-a',
          csrf_token: 'synthetic-csrf',
        })
      if (path.endsWith('/state')) return Response.json(f.status)
      if (path.includes('/candidates')) return Response.json(f.page)
      if (path.endsWith('/apply')) return Response.json(f.result)
      if (path.endsWith('/preview')) return Response.json(f.original)
      if (path.includes('/requests/')) return Response.json(f.unknown)
      if (path.includes('/requests?'))
        return Response.json({
          family: 'job',
          records: [f.unknown],
          start: 0,
          next_start: -1,
          limited: false,
          checked_at: changed,
        })
      if (path.endsWith('/records?start=0'))
        return Response.json({
          family: 'job',
          records: [f.positive],
          start: 0,
          next_start: -1,
          limited: false,
          checked_at: changed,
        })
      return Response.json(f.positive)
    },
  )
  const api = noticeArchivesApi,
    signal = new AbortController().signal
  await api.state('account-a', 'job', signal)
  await api.candidates('account-a', 'job', 'recent', 0, signal)
  await api.preview('account-a', 'job', 0, [jobNotice.id], signal)
  await api.apply('account-a', 'job', f.original.id, signal)
  await api.receipt('account-a', 'job', f.original.id, signal)
  await api.record('account-a', 'job', f.original.id, signal)
  await api.history('account-a', 'job', 0, signal)
  await api.requests('account-a', 'job', 0, signal)
  await api.recordedRequest('account-a', 'job', f.original.id, signal)
  const posts = calls.filter((call) => call.options?.method === 'POST')
  assert.equal(posts.length, 2)
  assert.equal(
    (posts[1].options!.headers as Record<string, string>)['X-CSRF-Token'],
    'synthetic-csrf',
  )
  assert.deepEqual(JSON.parse(posts[1].options!.body as string), {
    preview_id: f.original.id,
    confirm: true,
  })
  const before = calls.length
  await assert.rejects(
    api.candidates('account-a', 'job', 'recent', 1000, signal),
    /bounded private record/,
  )
  await assert.rejects(
    api.preview('account-a', 'job', 0, [jobNotice.id, jobNotice.id], signal),
    /bounded private record/,
  )
  assert.equal(calls.length, before)
  assert(
    calls
      .filter((call) => call.path !== '/api/auth/session')
      .every((call) => call.path.startsWith('/api/alerts/notice-archives/job/')),
  )
})

test('all archive request stages keep gateway text private, recheck account context and withhold aborted late401', async (t) => {
  const events: string[] = []
  windowFor(t, events)
  let mode = 'session-gateway',
    sessions = 0,
    release!: (value: Response) => void
  t.mock.method(globalThis, 'fetch', async (input: string | URL | Request) => {
    const path = String(input)
    if (path === '/api/auth/session') {
      sessions++
      if (mode === 'session-gateway')
        return Response.json({ detail: 'private-upstream-marker' }, { status: 503 })
      return Response.json({
        state: 'authenticated',
        context_id: mode === 'changed' && sessions > 1 ? 'account-b' : 'account-a',
      })
    }
    if (mode === 'late')
      return new Promise((resolve) => {
        release = resolve
      })
    if (mode === 'gateway')
      return Response.json({ detail: 'private-upstream-marker' }, { status: 503 })
    return Response.json(f.status)
  })
  const api = noticeArchivesApi
  for (const selected of ['session-gateway', 'gateway']) {
    mode = selected
    sessions = 0
    await assert.rejects(
      api.state('account-a', 'job', new AbortController().signal),
      (error: Error) => {
        assert.doesNotMatch(error.message, /private-upstream-marker/)
        return true
      },
    )
  }
  mode = 'changed'
  sessions = 0
  await assert.rejects(
    api.state('account-a', 'job', new AbortController().signal),
    /account changed/,
  )
  mode = 'late'
  sessions = 0
  const cancel = new AbortController(),
    pending = api.state('account-a', 'job', cancel.signal)
  await setImmediate()
  cancel.abort()
  release(Response.json({ detail: 'private-upstream-marker' }, { status: 401 }))
  await assert.rejects(pending)
  assert.deepEqual(events, [])
})

for (const boundary of ['before', 'after'] as const) {
  test(
    'existing job notice account ' + boundary + ' check keeps gateway details private',
    async (t) => {
      let sessions = 0
      t.mock.method(globalThis, 'fetch', async (input: string | URL | Request) => {
        const path = String(input)
        if (path === '/api/auth/session') {
          sessions++
          if (boundary === 'before' || sessions > 1)
            return Response.json({ detail: 'private-job-account-marker' }, { status: 503 })
          return Response.json({ state: 'authenticated', context_id: 'account-a' })
        }
        return Response.json({
          kind: 'portal_health',
          probe: 'job_health',
          revision: 1,
          notice_count: 1,
          last_evaluation: jobNotice.result,
          maintenance: { revision: 0, scheduled_windows: 0, window: null, changed_at: null },
          checked_at: created,
        })
      })
      await assert.rejects(
        jobNoticesApi.policy('account-a', 'portal_health', new AbortController().signal),
        (error: Error) => {
          assert.doesNotMatch(error.message, /private-job-account-marker/)
          return true
        },
      )
    },
  )
}
