import { Link } from 'react-router-dom'
import type { UseQueryResult } from '@tanstack/react-query'
import type { PortalItem } from '../../api/content-types'
import type { GroupDetail, PortalGroup } from '../../api/directory-types'
import type { ItemSharingReport } from '../../api/item-sharing'
import { RequestState } from '../../components/RequestState'
import { sharingWords } from './easy-builders'
import { StatusPill, TypeBadge } from './easy-kit'

export function SharingLookup({
  item,
  group,
  signedIn,
  itemSharing,
  groupDetail,
}: {
  item: PortalItem | null
  group: PortalGroup | null
  signedIn: boolean
  itemSharing: UseQueryResult<ItemSharingReport>
  groupDetail: UseQueryResult<GroupDetail>
}) {
  return (
    <section className="easy-card easy-lookup" aria-label="Quick lookup">
      <div className="easy-lookup-panel">
        <span className="easy-muted">Inspect an item&apos;s current sharing:</span>
        <span className="easy-item-name">
          <strong>{item ? item.title : 'No item picked yet'}</strong>
          {item ? <TypeBadge type={item.item_type} /> : null}
        </span>
        {!item ? (
          <p className="easy-muted">Pick an item in Step 1 below.</p>
        ) : !signedIn ? (
          <p>
            <Link to="/signin">Sign in to inspect sharing</Link>.
          </p>
        ) : (
          <>
            <RequestState
              loading={itemSharing.isPending}
              error={itemSharing.error}
              onRetry={() => void itemSharing.refetch()}
            />
            {itemSharing.data && !itemSharing.isError ? (
              <>
                <StatusPill
                  status={itemSharing.data.sharing === 'unknown' ? 'unknown' : 'ok'}
                  label={sharingWords(itemSharing.data.sharing, itemSharing.data.groups)}
                />
                {itemSharing.data.group_evidence === 'unavailable' ? (
                  <p className="easy-muted">
                    {itemSharing.data.limitations.find((note) =>
                      note.startsWith('Portal group sharing'),
                    ) ?? 'Portal did not report the item’s groups.'}
                  </p>
                ) : null}
              </>
            ) : null}
          </>
        )}
      </div>
      <div className="easy-lookup-panel">
        <span className="easy-muted">Inspect a group:</span>
        <strong>{group ? `Group: ${group.title}` : 'No group picked yet'}</strong>
        {group ? (
          <>
            <RequestState
              loading={groupDetail.isPending}
              error={groupDetail.error}
              hasData={Boolean(groupDetail.data)}
              onRetry={() => void groupDetail.refetch()}
            />
            <p className="easy-muted">
              Owner: {group.owner} · Access: {group.access} · Members:{' '}
              {groupDetail.data?.group.member_count ?? group.member_count ?? 'unknown'}
              {group.member_type ? ` · You are ${group.member_type}` : ''}. The Console has no list
              of a group&apos;s shared items — open the group in Portal to inspect it.
            </p>
          </>
        ) : (
          <p className="easy-muted">Pick a group in Step 2 below.</p>
        )}
      </div>
    </section>
  )
}
