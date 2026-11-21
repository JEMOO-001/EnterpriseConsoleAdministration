import type { PortalItem } from '../../../api/content-types'
import { formatShortDate } from '../easy-builders'
import { CopyId, StatusPill } from '../easy-kit'
import { folderText } from './item-facts'
import { groupAccessWords } from './shared-with-model'

/**
 * Details: the one place for every fact about this item — owner, sharing,
 * created, folder, the full item ID, and group access. The header above
 * carries only the name, type, summary and pills, so nothing here repeats
 * it. A fact the Console does not know is a dash, never a guessed value;
 * a fact whose read failed says so ("Could not load") instead of a dash.
 */
export function ItemDetailsGrid({
  item,
  sharingLabel,
  groupTitles,
  sharingError,
}: {
  item: PortalItem
  /** Null while the sharing level is still loading — no pill until it is known. */
  sharingLabel: string | null
  /** Null while the sharing report is still loading — a dash until it is known. */
  groupTitles: { title: string }[] | null
  /** The sharing read failed: both sharing rows say so instead of a dash. */
  sharingError: boolean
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
            {sharingError ? (
              'Could not load'
            ) : sharingLabel !== null ? (
              <StatusPill status="ok" label={`● ${sharingLabel}`} />
            ) : (
              '—'
            )}
          </dd>
        </div>
        <div>
          <dt>Created</dt>
          <dd>{formatShortDate(item.created_ms) || '—'}</dd>
        </div>
        <div>
          <dt>Folder</dt>
          <dd>{folderText(item.folder)}</dd>
        </div>
        <div>
          <dt>Item ID</dt>
          <dd>
            <CopyId id={item.id} full />
          </dd>
        </div>
        <div>
          <dt>Group access</dt>
          <dd>
            {sharingError
              ? 'Could not load'
              : groupTitles === null
                ? '—'
                : groupAccessWords(groupTitles)}
          </dd>
        </div>
      </dl>
    </section>
  )
}
