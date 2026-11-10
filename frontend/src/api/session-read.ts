/** Preserve HTTP refusal kind without returning raw response bodies to callers. */
export class ConsoleReadError extends Error {
  readonly status: number

  constructor(status: number, message: string) {
    super(message)
    this.status = status
    this.name = 'ConsoleReadError'
  }
}

export async function consoleResult<T>(
  response: Response,
  options: { activity?: boolean; fallbackMessage?: string } = {},
): Promise<T> {
  if (!response.ok) {
    if (response.status === 401) window.dispatchEvent(new Event('console-session-expired'))
    let message =
      options.fallbackMessage ??
      'The Console could not complete this request. Confirm the backend is running and retry.'
    try {
      const body = (await response.json()) as { detail?: unknown }
      if (typeof body.detail === 'string') message = body.detail
    } catch {
      /* Keep the recovery message for non-JSON gateway responses. */
    }
    throw new ConsoleReadError(response.status, message)
  }
  const body = (await response.json()) as T
  if (options.activity !== false) window.dispatchEvent(new Event('console-content-read'))
  return body
}

export async function readPortal<T>(path: string, signal: AbortSignal): Promise<T> {
  signal.throwIfAborted()
  const response = await fetch(path, {
    signal,
    headers: { Accept: 'application/json', 'X-Console-Request': '1' },
  })
  signal.throwIfAborted()
  const result = await consoleResult<T>(response)
  signal.throwIfAborted()
  return result
}
