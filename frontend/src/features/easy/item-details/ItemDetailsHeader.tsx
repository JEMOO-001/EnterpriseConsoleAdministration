import { Link } from 'react-router-dom'
import type { PortalItem } from '../../../api/content-types'
import { StatusPill, TypeBadge } from '../easy-kit'
import { sharingPillStatus } from './shared-with-model'

/**
 * Header card: name + type badge, the one plain-language summary of
 * what the signed-in user can reach, the sharing / access-problem pills,
 * and Check again. Owner, created, folder and the item ID live once,
 * in the Details card below — not repeated here.
 */
export function ItemDetailsHeader({
  item,
  sharingLabel,
  problemCount,
  summary,
  onCheckAgain,
}: {
  item: PortalItem
  /** Null while the sharing level is still loading — no pill until it is known. */
  sharingLabel: string | null
  problemCount: number
  /** Null while the facts behind it are still loading — no summary until it is true. */
  summary: string | null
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
        {summary ? (
          <p className="easy-detail-summary">{summary}</p>
        ) : (
          <p className="easy-detail-summary easy-muted">Checking what you can reach…</p>
        )}
        <div className="easy-detail-head-row">
          <div className="easy-detail-head-pills">
            {sharingLabel !== null ? (
              <StatusPill status={sharingPillStatus(sharingLabel)} label={`● ${sharingLabel}`} />
            ) : null}
            {problemCount > 0 ? (
              <StatusPill
                status="broken"
                label={`✕ ${problemCount} access ${problemCount === 1 ? 'problem' : 'problems'}`}
              />
            ) : null}
          </div>
          <button type="button" className="easy-button easy-button-navy" onClick={onCheckAgain}>
            Check again ↻
          </button>
        </div>
      </div>
    </section>
  )
}
