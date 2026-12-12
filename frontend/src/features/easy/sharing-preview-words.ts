import type { SharingRequestView } from '../../api/group-sharing'

/**
 * The unshare scope, stated in the preview: unsharing removes only this
 * item from the group. Its layers and services stay shared — there is no
 * batch unshare, and the dependency batch path only ever shares.
 */
export const UNSHARE_SCOPE_NOTE =
  'Removes only this item from the group. Its layers and services stay shared.'

/**
 * One plain sentence for the preview step, stating the additive effect
 * before Apply. Sharing adds the selected group and keeps the groups the
 * item is already shared with; unsharing removes only the selected group.
 * `titles` turns a list of group ids into display text (titles where known);
 * an empty before/after list falls back to the plain single-group sentence
 * (share) or "the item will be private" (unshare), so the private-item
 * case reads the same as before.
 */
export function additivePreviewSentence(
  record: Pick<
    SharingRequestView,
    'operation' | 'group_title' | 'before_groups' | 'requested_groups'
  >,
  titles: (ids: string[]) => string,
): string {
  if (record.operation === 'share') {
    return record.before_groups.length > 0
      ? `Sharing with ${record.group_title}, keeping ${titles(record.before_groups)}.`
      : `Sharing with ${record.group_title}.`
  }
  return record.requested_groups.length > 0
    ? `Removing ${record.group_title}, keeping ${titles(record.requested_groups)}.`
    : `Removing ${record.group_title}; the item will be private.`
}
