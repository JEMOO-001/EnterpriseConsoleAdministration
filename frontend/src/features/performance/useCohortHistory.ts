import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import {
  cohortHistoryApi,
  cohortHistoryHour,
  type CohortHistoryItem,
} from '../../api/cohort-history'
import { useConsoleSession } from '../auth/session-context'

export function useCohortHistory(hourInput: string) {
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
  let hour: string | null = null
  let selectionError: Error | null = null
  try {
    hour = cohortHistoryHour(`${hourInput}:00Z`)
  } catch {
    selectionError = new Error(
      'Choose a completed UTC hour within the last 30 days and configured retention.',
    )
  }
  const scope = JSON.stringify([context, hour])
  const [choice, setChoice] = useState<{ scope: string; item: CohortHistoryItem } | null>(null)
  const history = useQuery({
    queryKey: ['performance', context, 'cohort-history', hour],
    queryFn: ({ signal }) => cohortHistoryApi.read(hour!, signal),
    enabled: verified && hour !== null,
    retry: false,
    staleTime: Infinity,
    gcTime: 300_000,
    refetchInterval: false,
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
  })
  const data =
    verified && hour !== null && !history.isFetching && !history.isError ? history.data : undefined
  const selected =
    choice?.scope === scope
      ? data?.items.find(
          (item) =>
            item.trace_id === choice.item.trace_id &&
            item.probe === choice.item.probe &&
            item.source === choice.item.source &&
            item.started_at === choice.item.started_at,
        )
      : undefined
  const saved = useQuery({
    queryKey: [
      'performance',
      context,
      'cohort-saved',
      hour,
      selected?.trace_id,
      selected?.probe,
      selected?.source,
      selected?.started_at,
    ],
    queryFn: ({ signal }) => cohortHistoryApi.readSaved(selected!, signal),
    enabled: verified && selected !== undefined,
    retry: false,
    staleTime: Infinity,
    gcTime: 300_000,
    refetchInterval: false,
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
  })
  return {
    data,
    selected,
    busy: verified && history.isFetching,
    error: verified ? (selectionError ?? history.error) : null,
    canRefresh: verified && hour !== null && !history.isFetching,
    refresh: () => {
      if (verified && hour !== null && !history.isFetching)
        void history.refetch({ cancelRefetch: false })
    },
    choose: (item: CohortHistoryItem | null) => setChoice(item ? { scope, item } : null),
    savedBusy: Boolean(selected && saved.isFetching),
    savedError: selected ? saved.error : null,
    saved: selected && !saved.isFetching && !saved.isError ? saved.data : undefined,
    refreshSaved: () => {
      if (verified && selected && !saved.isFetching) void saved.refetch({ cancelRefetch: false })
    },
  }
}
