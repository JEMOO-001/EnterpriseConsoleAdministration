import { directoryApi } from '../../api/directory.ts'
import type { GroupsPage, PortalGroup } from '../../api/directory-types.ts'

export type GroupPageFetcher = (params: URLSearchParams, signal: AbortSignal) => Promise<GroupsPage>

/** Merge two group lists, "mine" first, de-duplicated by id. A group the
    signed-in user owns or belongs to keeps its membership; a group only the
    global search found is appended after it. */
export function mergeGroupLists(mine: PortalGroup[], extra: PortalGroup[]): PortalGroup[] {
  const seen = new Set(mine.map((group) => group.id))
  const merged = [...mine]
  for (const group of extra) {
    if (!seen.has(group.id)) {
      seen.add(group.id)
      merged.push(group)
    }
  }
  return merged
}

/** Load every page of a group listing (the API returns 20 per page and the
    pickers used to show only the first page, then only the first 8 rows of
    it). Follows `next_start` until Portal says -1. */
export async function fetchAllGroups(
  params: URLSearchParams,
  signal: AbortSignal,
  fetchPage: GroupPageFetcher = directoryApi.groups,
): Promise<PortalGroup[]> {
  const all: PortalGroup[] = []
  let start = 1
  for (;;) {
    const pageParams = new URLSearchParams(params)
    pageParams.set('start', String(start))
    const page = await fetchPage(pageParams, signal)
    for (const group of page.groups) {
      if (!all.some((entry) => entry.id === group.id)) all.push(group)
    }
    if (page.next_start === -1 || page.next_start <= start || page.next_start > page.total) break
    start = page.next_start
    if (signal.aborted) break
  }
  return all
}
