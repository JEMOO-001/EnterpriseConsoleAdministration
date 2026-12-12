/** Preserve HTTP refusal kind without returning raw response bodies to callers. */
export class ConsoleReadError extends Error {
  readonly status: number
  readonly traceId?: string

  constructor(status: number, message: string, traceId?: string) {
    super(traceId ? `${message} Console reference: ${traceId}.` : message)
    this.status = status
    this.traceId = traceId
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
    const traceId = response.headers.get('X-Console-Trace-ID')
    const reference = traceId && /^[a-f0-9]{32}$/i.test(traceId) ? traceId : undefined
    throw new ConsoleReadError(response.status, message, reference)
  }
  const body = (await response.json()) as T
  if (options.activity !== false) window.dispatchEvent(new Event('console-content-read'))
  return body
}

export async function readPortal<T>(path: string, signal: AbortSignal): Promise<T> {
  // A hung backend request used to hang the UI fetch until navigation: bound it
  // to 15 s (the health refresh already uses the same bound) while still
  // honouring the caller's abort signal. One combined signal is kept per source
  // signal, so parallel reads sharing one source (e.g. the hour investigation's
  // child signal) still share one fetch signal and one timeout window.
  const bounded = boundedSignal(signal)
  bounded.throwIfAborted()
  const response = await fetch(path, {
    signal: bounded,
    headers: { Accept: 'application/json', 'X-Console-Request': '1' },
  })
  bounded.throwIfAborted()
  const result = await consoleResult<T>(response)
  bounded.throwIfAborted()
  return result
}

const combinedSignals = new WeakMap<AbortSignal, AbortSignal>()

export function boundedSignal(signal: AbortSignal): AbortSignal {
  let combined = combinedSignals.get(signal)
  if (combined === undefined) {
    combined = AbortSignal.any([signal, AbortSignal.timeout(15_000)])
    combinedSignals.set(signal, combined)
  }
  return combined
}
