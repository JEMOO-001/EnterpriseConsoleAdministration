import type { MetricKind } from './metric-history'
import { boundedSignal, consoleResult } from './session-read.ts'

export interface UsageAssociationDestination {
  kind: MetricKind
  source: string
}

export interface UsageAssociations {
  source: string
  report_ref: string
  resource_ref: string
  source_checked_at: string
  checked_at: string
  destinations: UsageAssociationDestination[]
  basis: 'current_backend_configuration'
  dependency_status: 'not_established'
  historical_association: 'not_established'
  interpretation: string[]
}

const invalidResponse =
  'The configured source associations could not be verified for this report resource.'
const invalidSelection = 'Choose a configured Server, report and report resource.'
const validAlias = (value: unknown): value is string =>
  typeof value === 'string' && /^[a-z][a-z0-9_-]{0,47}$/.test(value)

export const validUsageAssociationSelection = (
  source: string,
  reportRef: string,
  resourceRef: string,
) =>
  validAlias(source) &&
  typeof reportRef === 'string' &&
  typeof resourceRef === 'string' &&
  /^report-[a-f0-9]{16}$/.test(reportRef) &&
  /^resource-[a-f0-9]{16}$/.test(resourceRef)

function refuse(): never {
  throw new Error(invalidResponse)
}

function record(value: unknown): Record<string, unknown> {
  return value !== null && typeof value === 'object' && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : refuse()
}

function utc(value: unknown): { text: string; micros: bigint } {
  if (typeof value !== 'string') refuse()
  const match = /^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})(?:\.(\d{1,6}))?(?:Z|[+-]00:00)$/.exec(value)
  if (!match) refuse()
  const time = Date.parse(value)
  if (!Number.isFinite(time) || new Date(time).toISOString().slice(0, 19) !== match[1]) refuse()
  return {
    text: value,
    micros: BigInt(Math.floor(time / 1000)) * 1_000_000n + BigInt((match[2] ?? '').padEnd(6, '0')),
  }
}

function associations(
  value: unknown,
  source: string,
  reportRef: string,
  resourceRef: string,
): UsageAssociations {
  const body = record(value)
  const sourceChecked = utc(body.source_checked_at)
  const checked = utc(body.checked_at)
  if (
    body.source !== source ||
    body.report_ref !== reportRef ||
    body.resource_ref !== resourceRef ||
    sourceChecked.micros > checked.micros ||
    body.basis !== 'current_backend_configuration' ||
    body.dependency_status !== 'not_established' ||
    body.historical_association !== 'not_established' ||
    !Array.isArray(body.destinations) ||
    body.destinations.length > 16 ||
    !Array.isArray(body.interpretation) ||
    body.interpretation.length > 8 ||
    body.interpretation.some(
      (note) => typeof note !== 'string' || !note.trim() || note.length > 2048,
    )
  )
    refuse()
  const seen = new Set<string>()
  const destinations = body.destinations.map((value): UsageAssociationDestination => {
    const item = record(value)
    if ((item.kind !== 'host' && item.kind !== 'database') || !validAlias(item.source)) refuse()
    const key = `${item.kind}:${item.source}`
    if (seen.has(key)) refuse()
    seen.add(key)
    return { kind: item.kind, source: item.source }
  })
  return {
    source,
    report_ref: reportRef,
    resource_ref: resourceRef,
    source_checked_at: sourceChecked.text,
    checked_at: checked.text,
    destinations,
    basis: 'current_backend_configuration',
    dependency_status: 'not_established',
    historical_association: 'not_established',
    interpretation: [...body.interpretation] as string[],
  }
}

export const usageAssociationsApi = {
  async read(
    source: string,
    report_ref: string,
    resource_ref: string,
    signal: AbortSignal,
  ): Promise<UsageAssociations> {
    const bounded = boundedSignal(signal)
    bounded.throwIfAborted()
    if (!validUsageAssociationSelection(source, report_ref, resource_ref))
      throw new Error(invalidSelection)
    const response = await fetch(
      `/api/monitoring/history/associations?${new URLSearchParams({ source, report_ref, resource_ref })}`,
      {
        method: 'GET',
        signal: bounded,
        credentials: 'same-origin',
        cache: 'no-store',
        headers: { Accept: 'application/json', 'X-Console-Request': '1' },
      },
    )
    bounded.throwIfAborted()
    let value: unknown
    try {
      value = await consoleResult<unknown>(response, {
        activity: false,
        fallbackMessage:
          'The configured source associations could not be read. Try again explicitly.',
      })
    } catch (error) {
      bounded.throwIfAborted()
      if (error instanceof SyntaxError) refuse()
      throw error
    }
    bounded.throwIfAborted()
    return associations(value, source, report_ref, resource_ref)
  },
}
