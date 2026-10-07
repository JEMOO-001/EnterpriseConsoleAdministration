import type { AccessReport, ContentPage, DependencyReport, ItemDetail } from './content-types'
import { readPortal } from './session-read'
export const contentApi = {
  search: (params: URLSearchParams, signal: AbortSignal) => {
    const page = new URLSearchParams(params)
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
