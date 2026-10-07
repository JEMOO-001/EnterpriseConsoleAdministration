import { useQuery } from '@tanstack/react-query'
import { fetchHealthOverview } from '../../api/health'
export function useHealthOverview() {
  return useQuery({
    queryKey: ['health-overview'],
    queryFn: ({ signal }) => fetchHealthOverview(signal),
    staleTime: 30_000,
    refetchInterval: 30_000,
    refetchOnWindowFocus: false,
  })
}
