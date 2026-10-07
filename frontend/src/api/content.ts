import type { AccessReport, ContentPage, DependencyReport, ItemDetail } from './content-types'

async function read<T>(path: string, signal: AbortSignal): Promise<T> {
  const response = await fetch(path, { signal, headers: { Accept: 'application/json' } })
  if (!response.ok) {
    if (response.status === 401) window.dispatchEvent(new Event('console-session-expired'))
    let message =
      'The Console could not complete this request. Confirm the backend is running and retry.'
    try {
      const body = (await response.json()) as { detail?: unknown }
      if (typeof body.detail === 'string') message = body.detail
    } catch {
      /* Keep the recovery message for non-JSON gateway responses. */
    }
    throw new Error(message)
  }
  const body = (await response.json()) as T
  window.dispatchEvent(new Event('console-content-read'))
  return body
}
export const contentApi = {
  search: (params: URLSearchParams, signal: AbortSignal) => {
    const page = new URLSearchParams(params)
    page.set('num', '20')
    return read<ContentPage>(`/api/content?${page}`, signal)
  },
  detail: (id: string, signal: AbortSignal) => read<ItemDetail>(`/api/content/${id}`, signal),
  dependencies: (id: string, signal: AbortSignal) =>
    read<DependencyReport>(`/api/dependencies/${id}`, signal),
  access: (id: string, username: string, signal: AbortSignal) =>
    read<AccessReport>(
      `/api/access/${id}${username ? `?username=${encodeURIComponent(username)}` : ''}`,
      signal,
    ),
}
export const validItemId = (value: string) => /^[a-fA-F0-9]{32}$/.test(value)
