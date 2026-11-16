import { useQuery } from '@tanstack/react-query'
import {
  hourEvidenceSelection,
  hourInvestigationApi,
  type HourEvidenceSelection,
} from '../../api/hour-investigation'
import { useConsoleSession } from '../auth/session-context'
import { comparisonHour } from './comparison-hour'
import { buildHourEvidenceRows } from './hour-evidence-rows'
import { baselineBoundaryField } from '../../api/baseline-boundary'

export function useHourInvestigation(
  source: string,
  reportRef: string,
  resourceRef: string,
  hourField: string,
  metric: HourEvidenceSelection['metric'] | undefined,
  baselineField = '',
) {
  const session = useConsoleSession()
  const context = session.status?.context_id
  const verified = Boolean(
    context &&
    session.canRead &&
    !session.pending &&
    !session.changing &&
    !session.error &&
    session.status?.state === 'authenticated',
  )
  const hour = comparisonHour(hourField)
  const boundary = baselineBoundaryField(baselineField, hour ?? '')
  const parsed =
    hour !== null && metric !== undefined && boundary !== undefined
      ? hourEvidenceSelection({
          source,
          report_ref: reportRef,
          resource_ref: resourceRef,
          hour_start: hour,
          metric,
          baseline_since: boundary,
        })
      : null
  const selection =
    parsed === null
      ? null
      : Object.freeze({
          ...parsed,
          metric: parsed.metric === null ? null : Object.freeze({ ...parsed.metric }),
        })
  const query = useQuery({
    queryKey: [
      'hour-investigation',
      context,
      source,
      reportRef,
      resourceRef,
      selection?.hour_start ?? null,
      selection?.metric?.kind ?? null,
      selection?.metric?.source ?? null,
      boundary === undefined ? 'invalid-boundary' : boundary,
    ],
    queryFn: async ({ signal }) => {
      const result = await hourInvestigationApi.read(selection!, signal)
      signal.throwIfAborted()
      return buildHourEvidenceRows(result)
    },
    enabled: false,
    retry: false,
    gcTime: 300_000,
    refetchInterval: false,
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
  })
  const selected = verified && selection !== null
  return {
    valid: selection !== null,
    busy: verified && query.isFetching,
    canRead: selected && !query.isFetching,
    data: selected && !query.isFetching && !query.isError ? query.data : undefined,
    error: selected ? query.error : null,
    read: () => {
      if (selected && !query.isFetching && hourEvidenceSelection(selection) !== null)
        void query.refetch({ cancelRefetch: false })
    },
  }
}
