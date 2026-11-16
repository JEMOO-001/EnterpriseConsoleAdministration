import { Link } from 'react-router-dom'
import type { PortalItem } from '../../../api/content-types'
import { formatShortDate } from '../easy-builders'
import { CopyId, StatusPill, TypeBadge } from '../easy-kit'
import { folderText } from './item-facts'

/**
 * Header card: name + type badge + sharing pill + access-problem pill, with
 * owner / created / folder on the right. The type appears once — the badge
 * beside the name carries it; nothing below repeats it.
 */
export function ItemDetailsHeader({
  item,
  sharingLabel,
  problemCount,
  onCheckAgain,
}: {
  item: PortalItem
  /** Null while the sharing level is still loading — no pill until it is known. */
  sharingLabel: string | null
  problemCount: number
  onCheckAgain: () => void
}) {
  return (
    <section className="easy-card easy-detail-head" aria-label={item.title}>
      <Link className="easy-back" to="/items">
        ← Back to Items
      </Link>
      <div className="easy-detail-head-main">
        <div className="easy-item-name">
          <h1>{item.title}</h1>
          <TypeBadge type={item.item_type} />
        </div>
        <div className="easy-detail-head-pills">
          {sharingLabel !== null ? <StatusPill status="ok" label={`● ${sharingLabel}`} /> : null}
          {problemCount > 0 ? (
            <StatusPill
              status="broken"
              label={`✕ ${problemCount} access ${problemCount === 1 ? 'problem' : 'problems'}`}
            />
          ) : null}
        </div>
        <dl className="easy-detail-head-facts">
          <div>
            <dt>Owner</dt>
            <dd>{item.owner}</dd>
          </div>
          <div>
            <dt>Created</dt>
            <dd>{formatShortDate(item.created_ms) || '—'}</dd>
          </div>
          <div>
            <dt>Folder</dt>
            <dd>{folderText(item.folder)}</dd>
          </div>
        </dl>
      </div>
      <div className="easy-detail-head-actions">
        <CopyId id={item.id} />
        <button type="button" className="easy-button easy-button-navy" onClick={onCheckAgain}>
          Check again ↻
        </button>
      </div>
    </section>
  )
}
