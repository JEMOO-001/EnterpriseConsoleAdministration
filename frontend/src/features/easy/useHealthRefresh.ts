import { useEffect, useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { fetchHealthOverview } from '../../api/health'

export function useHealthRefresh(availableAt?: string) {
  const queryClient = useQueryClient()
  const [now, setNow] = useState(Date.now)
  const remaining = Math.max(
    0,
    Math.ceil(((availableAt ? Date.parse(availableAt) : 0) - now) / 1000),
  )

  useEffect(() => {
    if (!availableAt || Date.parse(availableAt) <= Date.now()) return
    // One-second ticks are enough for a whole-second countdown; the old 250 ms
    // interval re-rendered the health view four times a second, forever.
    const timer = window.setInterval(() => {
      const next = Date.now()
      setNow(next)
      if (next >= Date.parse(availableAt)) window.clearInterval(timer)
    }, 1000)
    return () => window.clearInterval(timer)
  }, [availableAt])

  const mutation = useMutation({
    mutationFn: () => fetchHealthOverview(AbortSignal.timeout(15_000), true),
    onMutate: () => queryClient.cancelQueries({ queryKey: ['health-overview'] }),
    onSuccess: (data) => {
      setNow(Date.now())
      queryClient.setQueryData(['health-overview'], data)
    },
  })
  return { ...mutation, remaining }
}
