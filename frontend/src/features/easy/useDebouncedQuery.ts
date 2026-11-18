import { useEffect, useState } from 'react'

export function useDebouncedQuery(value: string, delayMs = 250) {
  const normalized = value.trim()
  const [query, setQuery] = useState(normalized)

  useEffect(() => {
    const timer = window.setTimeout(() => setQuery(normalized), delayMs)
    return () => window.clearTimeout(timer)
  }, [normalized, delayMs])

  return query
}
