import { useEffect, useMemo, useRef, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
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
  buildUrlToItemId,
  countAccessProblems,
  reachVerdictLine,
} from './graph-model'
import { buildSharedWith, missingGroupIds, sharingLabel } from './shared-with-model'
import { buildItemSummary } from './item-facts'

/**
 * Item details page (v3 design): header with a one-line summary, the
 * details grid (the one place for item facts), the dependency graph,
 * then one Sharing section ("Shared with" and "Investigate against a
 * user"). Nothing else on the page; the sidebar navigation is untouched.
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
  const signedIn = session.canRead && session.status?.state === 'authenticated'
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
    enabled: signedIn && valid,
    retry: false,
    staleTime: 30_000,
  })
  const mineGroups = useQuery({
    queryKey: ['groups-mine', contextId],
    queryFn: ({ signal }) => directoryApi.groups(new URLSearchParams({ mine: 'true' }), signal),
    enabled: signedIn && valid,
    retry: false,
    staleTime: 30_000,
  })
  const userTrace = useQuery({
    queryKey: ['user-trace', contextId, itemId, traceUser],
    queryFn: ({ signal }) => userTraceApi.read(itemId, traceUser, signal),
    enabled: signedIn && valid && traceUser.length > 0,
    retry: false,
    staleTime: 0,
  })
  // The sharing trace itself carries no privilege: its subject is
  // "allowlisted facts … never a full profile or privilege list", and a
  // step with no observed sharing route is "none" even though "privileges
  // can still grant access". The directory user detail does report the
  // Portal role, so fetch it for the traced user — that is what tells
  // the graphs whether they are looking at a Portal Administrator.
  // The signed-in identity is a second source for the signed-in user,
  // used when the directory read has not returned (or failed).
  const traceUserDetail = useQuery({
    queryKey: ['user-detail', contextId, traceUser],
    queryFn: ({ signal }) => directoryApi.user(traceUser, signal),
    enabled: signedIn && valid && traceUser.length > 0,
    retry: false,
    staleTime: 30_000,
  })
  const adminRole =
    traceUserDetail.data?.user.role ??
    (traceUser !== '' && traceUser === ownUsername
      ? (session.status?.identity?.role ?? null)
      : null)
  /** True for a Portal Administrator, false for a known non-admin, null
      while the administrator status was not established. */
  const isAdmin: boolean | null = adminRole === null ? null : adminRole === 'org_admin'

  // Plain computation, not memoised: the fallback list must react to the
  // mine list failing (data stays undefined then, so a memo on data alone
  // would never recompute and no fallback fetch would ever run).
  const missingIds = missingGroupIds(
    sharing.data?.groups ?? [],
    mineGroups.data?.groups ?? null,
    mineGroups.isError,
  )
  const fallbackGroups = useQueries({
    queries: missingIds.map((id) => ({
      queryKey: ['group-detail', contextId, id],
      queryFn: ({ signal }: { signal: AbortSignal }) => directoryApi.group(id, signal),
      enabled: signedIn && valid && validItemId(id),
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
  // Service URL → Portal item id, so a URL step in the trace adopts
  // the access of the item serving that URL instead of staying Not checked.
  const urlToItemId = useMemo(
    () => (dependencies.data ? buildUrlToItemId(dependencies.data) : new Map<string, string>()),
    [dependencies.data],
  )
  const reach = useMemo(
    () => (userTrace.data ? buildReachGraph(userTrace.data, { isAdmin, urlToItemId }) : undefined),
    [userTrace.data, isAdmin, urlToItemId],
  )
  const sharedWith = sharing.data
    ? buildSharedWith(
        sharing.data,
        mineGroups.data?.groups ?? null,
        fallbackGroups.filter((query) => query.data).map((query) => query.data!.group),
      )
    : undefined
  const brokenDependencies = structure?.nodes.filter((node) => node.status === 'broken').length ?? 0
  const problemCount = countAccessProblems(userTrace.data, brokenDependencies, isAdmin === true)
  // Header summary, only once the facts behind it are known: the
  // dependency counts come from the structure graph, the group count
  // from the sharing report, and the verdict from the user trace.
  const totalDependencies = structure
    ? structure.nodes.filter((node) => node.key !== detail.data?.item.id).length
    : 0
  const verifiedDependencies = structure
    ? structure.nodes.filter((node) => node.key !== detail.data?.item.id && node.status === 'ok')
        .length
    : 0
  // An administrator is never blocked by sharing, so the header
  // summary uses the effective verdict, not the sharing-only one, and
  // never names a sharing cut for them.
  const effectiveVerdict = isAdmin === true ? 'can_reach' : (userTrace.data?.verdict ?? null)
  const summary =
    detail.data?.item && structure && sharing.data
      ? buildItemSummary({
          itemType: detail.data.item.item_type,
          username: traceUser || 'This user',
          verdict: effectiveVerdict,
          groupCount: sharedWith?.rows.length ?? sharing.data.groups.length,
          verifiedDependencies,
          totalDependencies,
          cutTitle: isAdmin === true ? null : (userTrace.data?.cut_title ?? null),
        })
      : null
  // Enrichment of the shared groups: the mine list, then per-group detail
  // for groups it missed. Pending means facts are still arriving (dashes
  // for now); failed means some groups are still undescribed after every
  // source was tried — that gap is shown in the card, not hidden.
  const detailsPending = mineGroups.isPending || fallbackGroups.some((query) => query.isPending)
  const detailsFailed =
    (mineGroups.isError || fallbackGroups.some((query) => query.isError)) &&
    (sharedWith?.rows.some((row) => row.unknown) ?? false)

  function retryDependencies() {
    void dependencies.refetch()
  }
  function retryTrace() {
    void userTrace.refetch()
  }
  function retrySharing() {
    void sharing.refetch()
    void mineGroups.refetch()
    void queryClient.invalidateQueries({ queryKey: ['group-detail'] })
  }

  function checkAgain() {
    void queryClient.invalidateQueries({ queryKey: ['content-detail'] })
    void queryClient.invalidateQueries({ queryKey: ['dependencies'] })
    void queryClient.invalidateQueries({ queryKey: ['item-sharing'] })
    void queryClient.invalidateQueries({ queryKey: ['groups-mine'] })
    void queryClient.invalidateQueries({ queryKey: ['group-detail'] })
    void queryClient.invalidateQueries({ queryKey: ['user-detail'] })
    void queryClient.invalidateQueries({ queryKey: ['user-trace'] })
  }

  const item = detail.data?.item
  const structureState: GraphViewState = dependencies.isPending
    ? 'loading'
    : dependencies.error
      ? 'error'
      : 'ready'
  const reachState: GraphViewState = !signedIn
    ? 'signed-out'
    : traceUser === ''
      ? 'idle'
      : userTrace.isPending
        ? 'loading'
        : userTrace.error
          ? 'error'
          : 'ready'
  // The sharing report alone drives the card: the mine list only enriches
  // its rows, so a failed list must not turn the whole card into an error
  // — the enrichment gap is reported separately (detailsFailed).
  const sharedState = sharing.isPending ? 'loading' : sharing.error ? 'error' : 'ready'

  if (!valid)
    return (
      <div className="easy-page">
        <h1>Invalid Portal item ID</h1>
        <Link to="/items">Back to Items</Link>
      </div>
    )

  return (
    <div className="easy-page">
      <RequestState
        loading={detail.isPending}
        error={detail.error}
        hasData={Boolean(detail.data)}
        onRetry={() => void detail.refetch()}
      />
      {item ? (
        <>
          <ItemDetailsHeader
            item={item}
            sharingLabel={sharing.data ? sharingLabel(sharing.data) : null}
            problemCount={problemCount}
            summary={summary}
            onCheckAgain={checkAgain}
          />
          <ItemDetailsGrid item={item} onCheckAgain={checkAgain} />
          <DependencyGraph
            structure={structure}
            structureState={structureState}
            rootTitle={item.title}
            reach={reach}
            reachState={reachState}
            traceUsername={traceUser}
            verdictLine={reachVerdictLine(userTrace.data, isAdmin === true)}
            onRetryStructure={retryDependencies}
            onRetryReach={retryTrace}
          />
          {signedIn ? (
            <section className="easy-detail-sharing" aria-label="Sharing">
              <h2>Sharing</h2>
              <div className="easy-detail-below">
                <SharedWithCard
                  model={sharedWith}
                  state={sharedState}
                  itemId={item.id}
                  detailsPending={detailsPending}
                  detailsFailed={detailsFailed}
                  onRetry={retrySharing}
                />
                <InvestigateUserCard
                  traceUsername={traceUser}
                  onSelectUser={setTraceUser}
                  trace={userTrace.data}
                  isAdmin={isAdmin}
                  urlToItemId={urlToItemId}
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
                  onRetryTrace={retryTrace}
                />
              </div>
            </section>
          ) : null}
        </>
      ) : null}
    </div>
  )
}
