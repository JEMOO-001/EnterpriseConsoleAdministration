import type { PortalItem } from '../../../api/content-types'
import { formatShortDate } from '../easy-builders'
import { CopyId } from '../easy-kit'
import { folderText } from './item-facts'

/**
 * Details: the one place for the item's own facts — owner, created,
 * folder, the full item ID. Sharing lives once, in the header pill and
 * in the Shared with card below, so it is not repeated here as a
 * Sharing row and a Group access row. A fact the Console does not know
 * is a dash, never a guessed value; a fact whose read failed says whose
 * folders could not be loaded ("Could not load Nessren's folders")
 * instead of a bare "Could not load" — with a retry, not a dead end.
 */
export function ItemDetailsGrid({
  item,
  onCheckAgain,
}: {
  item: PortalItem
  /** Re-runs the item read after a failed folder lookup. */
  onCheckAgain: () => void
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
          <dt>Created</dt>
          <dd>{formatShortDate(item.created_ms) || '—'}</dd>
        </div>
        <div>
          <dt>Folder</dt>
          <dd>
            {item.folder === null ? (
              <>
                Could not load {item.owner}&rsquo;s folders{' '}
                <button
                  type="button"
                  className="easy-button easy-button-secondary"
                  onClick={onCheckAgain}
                >
                  Check again
                </button>
              </>
            ) : (
              folderText(item.folder)
            )}
          </dd>
        </div>
        <div>
          <dt>Item ID</dt>
          <dd>
            <CopyId id={item.id} full />
          </dd>
        </div>
      </dl>
    </section>
  )
}
