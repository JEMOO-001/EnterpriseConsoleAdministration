import type { AccessReport, ContentPage, DependencyReport, ItemDetail } from './content-types'
import { readPortal } from './session-read.ts'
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
  detail: (id: string, signal: AbortSignal) => readPortal<ItemDetail>(`/api/content/${id}`, signal),
  dependencies: (id: string, signal: AbortSignal) =>
    readPortal<DependencyReport>(`/api/dependencies/${id}`, signal),
  access: (id: string, username: string, signal: AbortSignal) =>
    readPortal<AccessReport>(
      `/api/access/${id}${username ? `?username=${encodeURIComponent(username)}` : ''}`,
      signal,
    ),
}
export const validItemId = (value: string) => /^[a-fA-F0-9]{32}$/.test(value)
