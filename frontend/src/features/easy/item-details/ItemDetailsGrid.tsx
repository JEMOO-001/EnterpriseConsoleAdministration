import type { PortalItem } from '../../../api/content-types'
import { formatShortDate } from '../easy-builders'
import { CopyId, StatusPill } from '../easy-kit'
import { groupAccessWords } from './shared-with-model'

/**
 * Details grid: every fact about this item in its own labelled place.
 * A fact the Console does not know is a dash, never a guessed value.
 */
export function ItemDetailsGrid({
  item,
  sharingLabel,
  groupTitles,
}: {
  item: PortalItem
  /** Null while the sharing level is still loading — no pill until it is known. */
  sharingLabel: string | null
  /** Null while the sharing report is still loading — a dash until it is known. */
  groupTitles: { title: string }[] | null
}) {
  return (
    <section className="easy-card" aria-label="Details">
      <h2>Details</h2>
      <dl className="easy-detail-grid">
        <div>
          <dt>Owner</dt>
          <dd>{item.owner}</dd>
        </div>
        <div>
          <dt>Sharing</dt>
          <dd>
            {sharingLabel !== null ? <StatusPill status="ok" label={`● ${sharingLabel}`} /> : '—'}
          </dd>
        </div>
        <div>
          <dt>Created</dt>
          <dd>{formatShortDate(item.created_ms) || '—'}</dd>
        </div>
        <div>
          <dt>Folder</dt>
          <dd>{item.folder ?? '—'}</dd>
        </div>
        <div>
          <dt>Item ID</dt>
          <dd>
            <CopyId id={item.id} />
          </dd>
        </div>
        <div>
          <dt>Group access</dt>
          <dd>{groupTitles === null ? '—' : groupAccessWords(groupTitles)}</dd>
        </div>
      </dl>
    </section>
  )
}
