export async function readPortal<T>(path: string, signal: AbortSignal): Promise<T> {
  const response = await fetch(path, {
    signal,
    headers: { Accept: 'application/json', 'X-Console-Request': '1' },
  })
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
