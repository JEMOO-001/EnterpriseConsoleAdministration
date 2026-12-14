/** Preserve HTTP refusal kind without returning raw response bodies to callers. */
export class ConsoleReadError extends Error {
  readonly status: number
  readonly traceId?: string
  /** The Console's own failure code; absent when the body did not come from a Console handler. */
  readonly code?: string

  constructor(status: number, message: string, traceId?: string, code?: string) {
    super(traceId ? `${message} Console reference: ${traceId}.` : message)
    this.status = status
    this.traceId = traceId
    this.code = code
    this.name = 'ConsoleReadError'
  }
}

const CONSOLE_CODE = /^[A-Z][A-Z0-9_]{1,63}$/

/**
 * Keep a refusal's reason only when it is the Console's own coded failure.
 *
 * Console handlers answer with `{detail, code}` and a fixed, safe message. A body
 * without a code (a gateway or proxy page, an upstream echo) and any 401 keep the
 * caller's fixed message instead, so raw upstream or session text never reaches
 * the page. Status and trace reference are preserved either way.
 */
export function safeConsoleFailure(error: ConsoleReadError, fallback: string): ConsoleReadError {
  if (error.code !== undefined && error.status !== 401) return error
  return new ConsoleReadError(error.status, fallback, error.traceId)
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
    let code: string | undefined
    try {
      const body = (await response.json()) as { detail?: unknown; code?: unknown }
      if (typeof body.detail === 'string') message = body.detail
      if (typeof body.code === 'string' && CONSOLE_CODE.test(body.code)) code = body.code
    } catch {
      /* Keep the recovery message for non-JSON gateway responses. */
    }
    const traceId = response.headers.get('X-Console-Trace-ID')
    const reference = traceId && /^[a-f0-9]{32}$/i.test(traceId) ? traceId : undefined
    throw new ConsoleReadError(response.status, message, reference, code)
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
