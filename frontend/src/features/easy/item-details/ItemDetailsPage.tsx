import { useEffect, useMemo, useRef, useState } from 'react'
import { useParams } from 'react-router-dom'
import { useQueries, useQuery, useQueryClient } from '@tanstack/react-query'
import { contentApi, validItemId } from '../../../api/content'
import { directoryApi } from '../../../api/directory'
import { itemSharingApi } from '../../../api/item-sharing'
import { userTraceApi } from '../../../api/user-trace'
import { RequestState } from '../../../components/RequestState'
import { useConsoleSession } from '../../auth/session-context'
import { DependencyGraph, type GraphViewState } from './DependencyGraph'
import { InvestigateUserCard } from './InvestigateUserCard'
import { ItemDetailsGrid } from './ItemDetailsGrid'
import { ItemDetailsHeader } from './ItemDetailsHeader'
import { SharedWithCard } from './SharedWithCard'
import {
  buildReachGraph,
  buildStructureGraph,
  countAccessProblems,
  reachVerdictLine,
} from './graph-model'
import { buildSharedWith, sharingLabel } from './shared-with-model'

/**
 * Item details page (v3 design): header, details grid, animated dependency
 * graph, then "Shared with" and "Investigate against a user" below it.
 * Nothing else on the page; the sidebar navigation is untouched.
 *
 * Data: item detail, dependencies and sharing load in parallel; the
 * user trace loads only once a user is picked (default: the signed-in
 * user); the group list loads once and per-group detail is fetched only
 * for shared groups the list missed. No hard-coded example data anywhere —
 * a fact the Console does not know is a dash.
 */
export function ItemDetailsPage() {
  const { itemId = '' } = useParams()
  const session = useConsoleSession()
  const queryClient = useQueryClient()
  const valid = validItemId(itemId)
  const contextId = session.status?.context_id
  const ownUsername =
    session.status?.state === 'authenticated'
      ? (session.status.identity?.username.trim() ?? '')
      : ''

  const [traceUser, setTraceUser] = useState('')
  const defaultedUser = useRef(false)
  useEffect(() => {
    if (!defaultedUser.current && ownUsername && traceUser === '') {
      defaultedUser.current = true
      setTraceUser(ownUsername)
    }
  }, [ownUsername, traceUser])

  const detail = useQuery({
    queryKey: ['content-detail', contextId, itemId],
    queryFn: ({ signal }) => contentApi.detail(itemId, signal),
    enabled: session.canRead && valid,
    retry: false,
    staleTime: 30_000,
  })
  const dependencies = useQuery({
    queryKey: ['dependencies', contextId, itemId],
    queryFn: ({ signal }) => contentApi.dependencies(itemId, signal),
    enabled: session.canRead && valid,
    retry: false,
    staleTime: 30_000,
  })
  const sharing = useQuery({
    queryKey: ['item-sharing', contextId, itemId],
    queryFn: ({ signal }) => itemSharingApi.read(itemId, signal),
    enabled: session.canRead && valid,
    retry: false,
    staleTime: 30_000,
  })
  const mineGroups = useQuery({
    queryKey: ['groups-mine', contextId],
    queryFn: ({ signal }) => directoryApi.groups(new URLSearchParams({ mine: 'true' }), signal),
    enabled: session.canRead,
    retry: false,
    staleTime: 30_000,
  })
  const userTrace = useQuery({
    queryKey: ['user-trace', contextId, itemId, traceUser],
    queryFn: ({ signal }) => userTraceApi.read(itemId, traceUser, signal),
    enabled: session.canRead && valid && traceUser.length > 0,
    retry: false,
    staleTime: 0,
  })

  const missingGroupIds = useMemo(() => {
    if (!sharing.data || !mineGroups.data) return []
    const mine = new Set(mineGroups.data.groups.map((group) => group.id))
    return sharing.data.groups.filter((group) => !mine.has(group.id)).map((group) => group.id)
  }, [sharing.data, mineGroups.data])
  const fallbackGroups = useQueries({
    queries: missingGroupIds.map((id) => ({
      queryKey: ['group-detail', contextId, id],
      queryFn: ({ signal }: { signal: AbortSignal }) => directoryApi.group(id, signal),
      enabled: session.canRead && validItemId(id),
      retry: false,
      staleTime: 30_000,
    })),
  })

  const structure = useMemo(
    () =>
      detail.data && dependencies.data
        ? buildStructureGraph(dependencies.data, detail.data.item)
        : undefined,
    [detail.data, dependencies.data],
  )
  const reach = useMemo(
    () => (userTrace.data ? buildReachGraph(userTrace.data) : undefined),
    [userTrace.data],
  )
  const sharedWith = sharing.data
    ? buildSharedWith(
        sharing.data,
        mineGroups.data?.groups ?? null,
        fallbackGroups.filter((query) => query.data).map((query) => query.data!.group),
      )
    : undefined
  const brokenDependencies = structure?.nodes.filter((node) => node.status === 'broken').length ?? 0
  const problemCount = countAccessProblems(userTrace.data, brokenDependencies)

  function checkAgain() {
    void queryClient.invalidateQueries({ queryKey: ['content-detail'] })
    void queryClient.invalidateQueries({ queryKey: ['dependencies'] })
    void queryClient.invalidateQueries({ queryKey: ['item-sharing'] })
    void queryClient.invalidateQueries({ queryKey: ['groups-mine'] })
    void queryClient.invalidateQueries({ queryKey: ['user-trace'] })
  }

  const item = detail.data?.item
  const structureState: GraphViewState = dependencies.isPending
    ? 'loading'
    : dependencies.error
      ? 'error'
      : 'ready'
  const reachState: GraphViewState =
    traceUser === ''
      ? 'idle'
      : userTrace.isPending
        ? 'loading'
        : userTrace.error
          ? 'error'
          : 'ready'
  const sharedState =
    sharing.isPending || mineGroups.isPending ? 'loading' : sharing.error ? 'error' : 'ready'

  return (
    <div className="easy-page">
      <RequestState
        loading={detail.isPending}
        error={detail.error}
        hasData={Boolean(detail.data)}
      />
      {item ? (
        <>
          <ItemDetailsHeader
            item={item}
            sharingLabel={sharing.data ? sharingLabel(sharing.data) : null}
            problemCount={problemCount}
            onCheckAgain={checkAgain}
          />
          <ItemDetailsGrid
            item={item}
            sharingLabel={sharing.data ? sharingLabel(sharing.data) : null}
            groupTitles={sharing.data ? sharing.data.groups : null}
          />
          <DependencyGraph
            structure={structure}
            structureState={structureState}
            rootTitle={item.title}
            reach={reach}
            reachState={reachState}
            traceUsername={traceUser}
            verdictLine={reachVerdictLine(userTrace.data)}
          />
          <div className="easy-detail-below">
            <SharedWithCard model={sharedWith} state={sharedState} itemId={item.id} />
            <InvestigateUserCard
              traceUsername={traceUser}
              onSelectUser={setTraceUser}
              trace={userTrace.data}
              traceState={
                traceUser === ''
                  ? 'idle'
                  : userTrace.isPending
                    ? 'loading'
                    : userTrace.error
                      ? 'error'
                      : 'ready'
              }
              traceError={userTrace.error}
            />
          </div>
        </>
      ) : null}
    </div>
  )
}
