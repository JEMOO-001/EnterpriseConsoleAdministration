function instant(value: unknown): { canonical: string; micros: bigint } | null {
  if (typeof value !== 'string' || value.length > 40) return null
  const match =
    /^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})(?:\.(\d{1,6}))?(Z|([+-])(\d{2}):(\d{2}))$/.exec(value)
  if (!match || Number(match[1].slice(0, 4)) < 1) return null
  const local = Date.parse(`${match[1]}Z`)
  if (!Number.isFinite(local) || new Date(local).toISOString().slice(0, 19) !== match[1])
    return null
  const offsetHours = Number(match[5] ?? 0)
  const offsetMinutes = Number(match[6] ?? 0)
  if (offsetHours > 23 || offsetMinutes > 59) return null
  const offset = (offsetHours * 60 + offsetMinutes) * (match[4] === '-' ? -1 : 1)
  const micros =
    BigInt(local) * 1000n + BigInt((match[2] ?? '').padEnd(6, '0')) - BigInt(offset) * 60_000_000n
  let seconds = micros / 1_000_000n
  let fraction = micros % 1_000_000n
  if (fraction < 0n) {
    seconds--
    fraction += 1_000_000n
  }
  const prefix = new Date(Number(seconds) * 1000).toISOString().slice(0, 19)
  if (!/^\d{4}-/.test(prefix) || Number(prefix.slice(0, 4)) < 1) return null
  return {
    canonical: `${prefix}${fraction === 0n ? '' : `.${fraction.toString().padStart(6, '0')}`}Z`,
    micros,
  }
}

/** Undefined is invalid; null means no operator-declared boundary. */
export function baselineBoundary(value: unknown, hour: string): string | null | undefined {
  if (value === null || value === undefined) return null
  const boundary = instant(value)
  const selected = instant(hour)
  return boundary !== null && selected !== null && boundary.micros <= selected.micros
    ? boundary.canonical
    : undefined
}

export function baselineBoundaryField(field: string, hour: string): string | null | undefined {
  if (field === '') return null
  if (!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2}(?:\.\d{1,6})?)?$/.test(field)) return undefined
  return baselineBoundary(`${field.length === 16 ? `${field}:00` : field}Z`, hour)
}

export function comparisonBoundaryMatches(value: unknown, expected: string | null, hour: string) {
  if (!value || typeof value !== 'object' || Array.isArray(value)) return false
  const body = value as Record<string, unknown>
  const actual = baselineBoundary(body.baseline_since, hour)
  const selected = baselineBoundary(expected, hour)
  const basis = Object.hasOwn(body, 'boundary_basis') ? body.boundary_basis : 'not_supplied'
  return (
    actual !== undefined &&
    selected !== undefined &&
    actual === selected &&
    basis === (selected === null ? 'not_supplied' : 'operator_declared')
  )
}
