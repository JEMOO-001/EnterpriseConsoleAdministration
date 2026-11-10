import type { AccessReport, ContentPage, DependencyReport, ItemDetail } from './content-types'
import { readPortal } from './session-read.ts'
import { metadataChecks } from './item-metadata.ts'
export const contentApi = {
  search: (params: URLSearchParams, signal: AbortSignal) => {
    const page = new URLSearchParams()
    for (const name of ['q', 'owner', 'item_type', 'sharing', 'start']) {
      const value = params.get(name)
      if (value) page.set(name, value)
    }
    page.set('num', '20')
    return readPortal<ContentPage>(`/api/content?${page}`, signal)
  },
  detail: async (id: string, signal: AbortSignal) => {
    const detail = await readPortal<ItemDetail>(`/api/content/${id}`, signal)
    if (!detail || typeof detail !== 'object' || Array.isArray(detail))
      throw new Error('The item metadata review could not be verified.')
    return { ...detail, metadata_checks: metadataChecks(detail.metadata_checks) }
  },
  dependencies: async (id: string, signal: AbortSignal) => {
    const report = await readPortal<DependencyReport>(`/api/dependencies/${id}`, signal)
    const { dependencySharingChecks } = await import('./dependency-sharing.ts')
    signal.throwIfAborted()
    if (!report || typeof report !== 'object' || Array.isArray(report))
      throw new Error('The dependency sharing review could not be verified.')
    return { ...report, sharing_checks: dependencySharingChecks(report) }
  },
  access: (id: string, username: string, signal: AbortSignal) =>
    readPortal<AccessReport>(
      `/api/access/${id}${username ? `?username=${encodeURIComponent(username)}` : ''}`,
      signal,
    ),
}
export const validItemId = (value: string) => /^[a-fA-F0-9]{32}$/.test(value)
