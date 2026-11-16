import { lazy, Suspense } from 'react'
import { useQuery } from '@tanstack/react-query'
import { ArrowLeft, ExternalLink, GitBranch, ShieldCheck } from 'lucide-react'
import { Link, useParams } from 'react-router-dom'
import { contentApi, validItemId } from '../../api/content'
import { PageHeading } from '../../components/PageHeading'
import { RequestState } from '../../components/RequestState'
import { SharingBadge } from './SharingBadge'
import { ScopeNotice } from './ScopeNotice'
import { useConsoleSession } from '../auth/session-context'

const MetadataReview = lazy(() =>
  import('./MetadataReview').then((module) => ({ default: module.MetadataReview })),
)
const ItemSharingPanel = lazy(() =>
  import('./ItemSharingPanel').then((module) => ({ default: module.ItemSharingPanel })),
)
const GroupSharingActionsPanel = lazy(() =>
  import('./GroupSharingActionsPanel').then((module) => ({
    default: module.GroupSharingActionsPanel,
  })),
)

export function ItemDetailPage() {
  const session = useConsoleSession()
  const id = (useParams().itemId ?? '').toLowerCase()
  const valid = validItemId(id)
  const query = useQuery({
    queryKey: ['item', session.status?.context_id, id],
    queryFn: ({ signal }) => contentApi.detail(id, signal),
    enabled: valid && session.canRead,
    retry: false,
    staleTime: 30_000,
  })
  return (
    <>
      <Link className="back-link" to="/content">
        <ArrowLeft size={16} />
        Content & apps
      </Link>
      <PageHeading
        title={query.data?.item.title ?? 'Item details'}
        description="Observed metadata and configuration references for this Portal item."
      />
      {!valid ? (
        <p role="alert">Enter a valid 32-character Portal item ID from the content inventory.</p>
      ) : (
        <RequestState loading={query.isPending} error={query.error} hasData={Boolean(query.data)} />
      )}
      {query.data ? (
        <>
          <ScopeNotice scope={query.data.scope} />
          <section className="settings-section">
            <h2>Item metadata</h2>
            <dl className="settings-list">
              <div>
                <dt>Item ID</dt>
                <dd>
                  <code>{id}</code>
                </dd>
              </div>
              <div>
                <dt>Type</dt>
                <dd>{query.data.item.item_type}</dd>
              </div>
              <div>
                <dt>Owner</dt>
                <dd>{query.data.item.owner}</dd>
              </div>
              <div>
                <dt>Sharing</dt>
                <dd>
                  <SharingBadge sharing={query.data.item.sharing} />
                </dd>
              </div>
              <div>
                <dt>Tags</dt>
                <dd>{query.data.item.tags.join(', ') || 'Not reported'}</dd>
              </div>
              <div>
                <dt>Configuration</dt>
                <dd>{query.data.data_status.replaceAll('_', ' ')}</dd>
              </div>
              <div>
                <dt>Portal item</dt>
                <dd>
                  <a href={query.data.item.portal_item_url} target="_blank" rel="noreferrer">
                    Open native item page
                    <ExternalLink size={14} />
                  </a>
                </dd>
              </div>
            </dl>
          </section>
          <div className="detail-actions">
            <Link className="button button-primary" to={`/dependencies?item=${id}`}>
              <GitBranch size={16} />
              Inspect dependencies
            </Link>
            <Link className="button button-secondary" to={`/access?item=${id}`}>
              <ShieldCheck size={16} />
              Investigate access
            </Link>
          </div>
          <Suspense fallback={<p role="status">Loading group sharing…</p>}>
            <ItemSharingPanel itemId={id} />
          </Suspense>
          <Suspense fallback={<p role="status">Loading sharing actions…</p>}>
            <GroupSharingActionsPanel itemId={id} itemOwner={query.data.item.owner} />
          </Suspense>
          <Suspense fallback={<p role="status">Loading metadata review…</p>}>
            <MetadataReview checks={query.data.metadata_checks} />
          </Suspense>
          <section className="configuration-references">
            <h2>Configuration references</h2>
            {query.data.references.length ? (
              <ul className="reference-list">
                {query.data.references.map((ref, index) => (
                  <li key={`${ref.path}-${index}`}>
                    <span>
                      {ref.kind === 'item' ? (
                        <Link to={`/content/${ref.target}`}>{ref.target}</Link>
                      ) : (
                        ref.target
                      )}
                    </span>
                    <code>{ref.path}</code>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="muted">
                No recognized references were extracted. This is not proof that the item has no
                dependencies.
              </p>
            )}
            <ul className="inspection-notes">
              {query.data.notes.map((note, index) => (
                <li key={`${index}-${note}`}>{note}</li>
              ))}
            </ul>
          </section>
        </>
      ) : null}
    </>
  )
}
