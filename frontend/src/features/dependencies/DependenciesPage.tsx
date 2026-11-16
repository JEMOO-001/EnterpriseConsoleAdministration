import { useQuery } from '@tanstack/react-query'
import { lazy, Suspense } from 'react'
import { ShieldCheck } from 'lucide-react'
import { Link, useSearchParams } from 'react-router-dom'
import { contentApi, validItemId } from '../../api/content'
import { PageHeading } from '../../components/PageHeading'
import { RequestState } from '../../components/RequestState'
import { ScopeNotice } from '../content/ScopeNotice'
import { DependencyList } from './DependencyList'
import { InspectionForm } from './InspectionForm'
import { useConsoleSession } from '../auth/session-context'
import { ItemPicker } from '../content/ItemPicker'

const DependencySharing = lazy(() =>
  import('./DependencySharing').then((m) => ({ default: m.DependencySharing })),
)
const ReverseReferences = lazy(() =>
  import('./ReverseReferences').then((m) => ({ default: m.ReverseReferences })),
)

export function DependenciesPage() {
  const session = useConsoleSession()
  const [params, setParams] = useSearchParams()
  const id = (params.get('item') ?? '').toLowerCase()
  const valid = validItemId(id)
  const query = useQuery({
    queryKey: ['dependencies', session.status?.context_id, id],
    queryFn: ({ signal }) => contentApi.dependencies(id, signal),
    enabled: valid && session.canRead,
    retry: false,
    staleTime: 30_000,
  })
  function inspect(item: string) {
    if (item === id) void query.refetch()
    else setParams({ item })
  }
  return (
    <>
      <PageHeading
        title="Dependencies"
        description="Follow common app, map, layer, and service references from a Portal item."
      />
      <details className="picker-disclosure" open={!valid ? true : undefined}>
        <summary>{valid ? 'Browse another item' : 'Browse items to inspect'}</summary>
        <ItemPicker busy={query.isFetching} actionLabel="Inspect dependencies" onSelect={inspect} />
      </details>
      <details className="picker-disclosure">
        <summary>Advanced: inspect a known item ID</summary>
        <InspectionForm key={id} itemId={id} busy={query.isFetching} onInspect={inspect} />
      </details>
      {!id ? (
        <div className="empty-state">
          <h2>Start with an application or map</h2>
          <p>
            The inspection records local item relationships, sharing, and unresolved references.
            Cycles and repeated links remain visible.
          </p>
        </div>
      ) : !valid ? (
        <p role="alert">Enter a valid 32-character item ID.</p>
      ) : (
        <RequestState loading={query.isPending} error={query.error} hasData={Boolean(query.data)} />
      )}
      {query.data ? (
        <>
          <ScopeNotice scope={query.data.scope} />
          {query.data.truncated || query.data.warnings.length ? (
            <div className="inspection-warning" role="status">
              <strong>Inspection has limits</strong>
              <ul>
                {query.data.warnings.map((note, index) => (
                  <li key={`${index}-${note}`}>{note}</li>
                ))}
              </ul>
            </div>
          ) : null}
          <DependencyList report={query.data} />
          <Suspense fallback={<p className="muted">Loading sharing review…</p>}>
            <DependencySharing key={id} report={query.data} />
          </Suspense>
          <div className="detail-actions">
            <Link className="button button-secondary" to={`/access?item=${id}`}>
              <ShieldCheck size={16} />
              Investigate sharing access
            </Link>
          </div>
          <p className="check-meta">
            Inspected {new Date(query.data.checked_at).toLocaleString()} · Maximum depth{' '}
            {query.data.max_depth}, {query.data.max_nodes} nodes · Common item-data references only.
            External services, custom code, resources and relatedItems are not inspected. Reverse
            item-ID lookup is separate, below.
          </p>
        </>
      ) : null}
      {valid ? (
        <Suspense fallback={<p className="muted">Loading where-used lookup…</p>}>
          <ReverseReferences
            key={id}
            itemId={id}
            canRefreshItem={
              query.data?.nodes.some(
                (node) => node.item?.id === id && node.data_status === 'parsed',
              ) ?? false
            }
          />
        </Suspense>
      ) : null}
    </>
  )
}
