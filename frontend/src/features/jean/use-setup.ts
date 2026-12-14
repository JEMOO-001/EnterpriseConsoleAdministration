import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { readSetupStatus, type SetupStatus } from '../../api/setup'

const SETUP_KEY = ['jean-setup']

/** Setup status, shared by the Home banner, Settings and the setup guide. */
export function useSetupStatus() {
  return useQuery({
    queryKey: SETUP_KEY,
    queryFn: ({ signal }) => readSetupStatus(signal),
    retry: false,
  })
}

/** Save a setup change; the answer is the new status, so every page sees it at once. */
export function useSetupSave<T>(save: (value: T) => Promise<SetupStatus>) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: save,
    onSuccess: (status) => client.setQueryData(SETUP_KEY, status),
  })
}
