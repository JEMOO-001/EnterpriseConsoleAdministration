import { ConsoleReadError, boundedSignal, consoleResult } from './session-read.ts'
import {
  cohortObject,
  invalidCohort,
  projectCohortQuery,
  projectCohortReport,
  validCohortAlias,
  validCohortTrace,
} from './cohort-projection.ts'
import type { CohortExecution, CohortReport } from './cohort-types.ts'

const unavailable =
  'The observed query comparison is unavailable. Check the configured service and this account’s access.'

async function response(
  path: string,
  signal: AbortSignal,
  messages: { unavailable?: string; expired?: string } = {},
): Promise<{ body: unknown; trace: string | null }> {
  const bounded = boundedSignal(signal)
  bounded.throwIfAborted()
  let result: Response
  try {
    result = await fetch(path, {
      method: 'GET',
      signal: bounded,
      credentials: 'same-origin',
      cache: 'no-store',
      headers: { Accept: 'application/json', 'X-Console-Request': '1' },
    })
  } catch {
    bounded.throwIfAborted()
    throw new Error(messages.unavailable ?? unavailable)
  }
  bounded.throwIfAborted()
  let body: unknown
  try {
    body = await consoleResult<unknown>(result, {
      activity: false,
      fallbackMessage: messages.unavailable ?? unavailable,
    })
  } catch (error) {
    bounded.throwIfAborted()
    if (error instanceof ConsoleReadError) {
      throw new ConsoleReadError(
        error.status,
        error.status === 401
          ? (messages.expired ??
              'Your Console session ended. Sign in before running another observed query.')
          : (messages.unavailable ?? unavailable),
      )
    }
    throw new Error(invalidCohort)
  }
  bounded.throwIfAborted()
  return { body, trace: result.headers.get('X-Console-Trace-ID') }
}

export const cohortProbesApi = {
  async read(
    traceId: string,
    probe: string,
    source: string,
    signal: AbortSignal,
  ): Promise<CohortReport> {
    signal.throwIfAborted()
    if (
      typeof traceId !== 'string' ||
      typeof probe !== 'string' ||
      typeof source !== 'string' ||
      !validCohortTrace(traceId) ||
      !validCohortAlias(probe) ||
      !validCohortAlias(source)
    )
      throw new Error('Choose a saved capture from your private history.')
    const retained = await response(`/api/performance/cohort-probes/${traceId}`, signal, {
      unavailable:
        'The saved query evidence is unavailable. Refresh history or choose another capture.',
      expired: 'Your Console session ended. Sign in to read private saved evidence.',
    })
    signal.throwIfAborted()
    const report = projectCohortReport(retained.body, traceId, probe, source)
    signal.throwIfAborted()
    return report
  },
  async run(probe: string, source: string, signal: AbortSignal): Promise<CohortExecution> {
    signal.throwIfAborted()
    if (!validCohortAlias(probe) || !validCohortAlias(source))
      throw new Error('Choose a configured service probe and Server alias.')
    const capture = await response(
      `/api/performance/cohort-probes/run?${new URLSearchParams({ probe })}`,
      signal,
    )
    const body = cohortObject(capture.body)
    if (
      body.recording !== 'provisional' ||
      capture.trace === null ||
      !validCohortTrace(capture.trace)
    )
      throw new Error(invalidCohort)
    const query = projectCohortQuery(body.query, probe, source)
    signal.throwIfAborted()
    let retained: { body: unknown; trace: string | null }
    try {
      retained = await response(`/api/performance/cohort-probes/${capture.trace}`, signal)
    } catch (error) {
      signal.throwIfAborted()
      if (error instanceof ConsoleReadError && error.status === 401) throw error
      return { traceId: capture.trace, query, report: null, reportUnavailable: true }
    }
    signal.throwIfAborted()
    const report = projectCohortReport(retained.body, capture.trace, probe, source)
    // Compare the projected query, not arbitrary response objects or private extras.
    if (JSON.stringify(report.query) !== JSON.stringify(query)) throw new Error(invalidCohort)
    return { traceId: capture.trace, query, report, reportUnavailable: false }
  },
}
