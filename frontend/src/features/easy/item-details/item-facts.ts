/**
 * Display text for one item fact the Console may not know. A fact that is
 * genuinely absent (root folder) is a dash; a fact the Console failed to
 * load is named as a failure, never shown as absent.
 */
export function folderText(folder: string | null): string {
  if (folder === null) return 'Could not load'
  if (folder === '') return '—'
  return folder
}
