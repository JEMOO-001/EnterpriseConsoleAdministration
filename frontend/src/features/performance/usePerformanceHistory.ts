import { useSearchParams } from 'react-router-dom'
import { operationsApi } from '../../api/operations'
import { useOperationsQuery } from '../operations/useOperationsQuery'

export function usePerformanceHistory() {
  const [params] = useSearchParams()
  const start = params.get('start') ?? '1'
  return useOperationsQuery('traces', ['performance', start], (signal) =>
    operationsApi.traces(new URLSearchParams({ start }), signal),
  )
}
