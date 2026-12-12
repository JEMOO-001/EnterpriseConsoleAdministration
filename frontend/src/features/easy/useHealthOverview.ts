import { useQuery } from '@tanstack/react-query'
import { fetchHealthOverview } from '../../api/health'
export function useHealthOverview() {
  return useQuery({
    queryKey: ['health-overview'],
    queryFn: ({ signal }) => fetchHealthOverview(signal),
    staleTime: 30_000,
    // Poll only while the tab is visible; a hidden tab resumes on return.
    refetchInterval: () => (document.visibilityState === 'visible' ? 30_000 : false),
    refetchOnWindowFocus: false,
  })
}
