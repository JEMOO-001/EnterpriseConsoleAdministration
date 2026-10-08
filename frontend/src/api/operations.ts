import { authApi } from './auth.ts'
import { consoleResult, readPortal } from './session-read.ts'
import type {
  CollectorJob,
  CollectorSchedule,
  ConsoleSelfHealth,
  JobsPage,
  SchedulesPage,
  TraceDetail,
  TracesPage,
  CollectorKind,
} from './operations-types'

function pageParams(params: URLSearchParams, trace = false) {
  const page = new URLSearchParams({ num: '20' })
  for (const name of trace ? ['start', 'status', 'operation'] : ['start']) {
    const value = params.get(name)
    if (value) page.set(name, value)
  }
  return page
}

async function writeOperation<T>(
  context: string,
  path: string,
  method: 'POST' | 'PATCH',
  body: object = {},
) {
  const session = await authApi.session()
  if (session.state !== 'authenticated') {
    window.dispatchEvent(new Event('console-session-expired'))
    throw new Error('Sign in to manage your Console collector jobs.')
  }
  if (session.context_id !== context)
    throw new Error('Your signed-in account changed. Review this action and try again.')
  return consoleResult<T>(
    await fetch(path, {
      method,
      credentials: 'same-origin',
      headers: {
        Accept: 'application/json',
        'Content-Type': 'application/json',
        'X-CSRF-Token': session.csrf_token,
      },
      body: JSON.stringify(body),
    }),
  )
}

export const operationsApi = {
  traces: (params: URLSearchParams, signal: AbortSignal) =>
    readPortal<TracesPage>(`/api/traces?${pageParams(params, true)}`, signal),
  trace: (id: string, signal: AbortSignal) =>
    readPortal<TraceDetail>(`/api/traces/${encodeURIComponent(id)}`, signal),
  jobs: (params: URLSearchParams, signal: AbortSignal) =>
    readPortal<JobsPage>(`/api/jobs?${pageParams(params)}`, signal),
  runHealth: (context: string) =>
    writeOperation<CollectorJob>(context, '/api/jobs', 'POST', { kind: 'portal_health' }),
  runInventory: (context: string) =>
    writeOperation<CollectorJob>(context, '/api/jobs', 'POST', { kind: 'enterprise_inventory' }),
  runMonitoring: (context: string) =>
    writeOperation<CollectorJob>(context, '/api/jobs', 'POST', { kind: 'monitoring_collection' }),
  runMetrics: (context: string) =>
    writeOperation<CollectorJob>(context, '/api/jobs', 'POST', { kind: 'metric_collection' }),
  cancelJob: (context: string, id: string) =>
    writeOperation<CollectorJob>(context, `/api/jobs/${encodeURIComponent(id)}/cancel`, 'POST'),
  retryJob: (context: string, id: string) =>
    writeOperation<CollectorJob>(context, `/api/jobs/${encodeURIComponent(id)}/retry`, 'POST'),
  schedules: (signal: AbortSignal) => readPortal<SchedulesPage>('/api/schedules', signal),
  createSchedule: (
    context: string,
    interval_seconds: number,
    enabled: boolean,
    kind: CollectorKind = 'portal_health',
  ) =>
    writeOperation<CollectorSchedule>(context, '/api/schedules', 'POST', {
      kind,
      interval_seconds,
      enabled,
    }),
  updateSchedule: (
    context: string,
    id: string,
    patch: { interval_seconds?: number; enabled?: boolean },
  ) =>
    writeOperation<CollectorSchedule>(
      context,
      `/api/schedules/${encodeURIComponent(id)}`,
      'PATCH',
      patch,
    ),
  selfHealth: (signal: AbortSignal) =>
    readPortal<ConsoleSelfHealth>('/api/system/self-health', signal),
}

export const validOperationId = (value: string) =>
  /^[a-f\d]{32}$/i.test(value) ||
  /^[a-f\d]{8}-[a-f\d]{4}-[a-f\d]{4}-[a-f\d]{4}-[a-f\d]{12}$/i.test(value)
