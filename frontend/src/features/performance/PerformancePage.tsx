import { useSearchParams } from 'react-router-dom'
import { RefreshCw } from 'lucide-react'
import { performanceApi, validPerformanceId } from '../../api/performance'
import { PageHeading } from '../../components/PageHeading'
import { OperationsState } from '../operations/OperationsState'
import { useOperationsQuery } from '../operations/useOperationsQuery'
import { PerformanceChooser } from './PerformanceChooser'
import { PerformanceReport } from './PerformanceReport'
import { PerformanceProbeControls } from './PerformanceProbeControls'
import { ServerInformationProbeControls } from './ServerInformationProbeControls'
import { ServiceQueryProbeControls } from './ServiceQueryProbeControls'
import { usePerformanceHistory } from './usePerformanceHistory'
import { CohortHistoryPanel } from './CohortHistoryPanel'

export function PerformancePage() {
  const [params] = useSearchParams()
  const id = params.get('trace') ?? ''
  const valid = validPerformanceId(id)
  const history = usePerformanceHistory()
  const diagnosis = useOperationsQuery(
    'performance',
    [id],
    (signal) => performanceApi.diagnosis(id, signal),
    { valid },
  )
  return (
    <>
      <PageHeading
        title="Performance"
        description="Run fixed Portal, Server and service probes, then inspect your private Console timings, earlier comparable runs and ranked evidence."
      />
      {history.data ? <p className="operations-limits">{history.data.scope}</p> : null}
      <PerformanceProbeControls />
      <ServerInformationProbeControls />
      <ServiceQueryProbeControls />
      <CohortHistoryPanel />
      <PerformanceChooser page={history} />
      {id && !valid ? (
        <div className="error-notice" role="alert">
          Choose a valid operation from your private history.
        </div>
      ) : null}
      {valid ? (
        <>
          <div className="section-heading">
            <h2>Private operation diagnosis</h2>
            <button
              className="button button-secondary"
              disabled={diagnosis.isFetching}
              onClick={() => void diagnosis.refetch()}
            >
              <RefreshCw size={16} /> Refresh diagnosis
            </button>
          </div>
          <OperationsState
            loading={diagnosis.isPending}
            error={diagnosis.error}
            hasData={Boolean(diagnosis.data)}
          />
          {diagnosis.data ? <PerformanceReport diagnosis={diagnosis.data} /> : null}
        </>
      ) : !id ? (
        <p className="operations-limits">
          Choose an operation to inspect measured spans. DNS, TLS, browser, service and database
          phases remain unknown unless separately measured.
        </p>
      ) : null}
    </>
  )
}
