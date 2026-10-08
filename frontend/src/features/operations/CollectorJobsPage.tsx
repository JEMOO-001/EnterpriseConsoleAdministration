import { useSearchParams } from 'react-router-dom'
import { Play, RefreshCw } from 'lucide-react'
import { operationsApi } from '../../api/operations'
import { inventoryApi } from '../../api/inventory'
import { monitoringApi } from '../../api/monitoring'
import { DirectoryPagination } from '../directory/DirectoryPagination'
import { ConsoleWorkerHealth } from './ConsoleWorkerHealth'
import { CollectorJobList } from './CollectorJobList'
import { CollectorSchedules } from './CollectorSchedules'
import { BackendCollectionStart } from './BackendCollectionStart'
import { OperationsState } from './OperationsState'
import { useOperationsQuery } from './useOperationsQuery'
import { useOperationAction } from './useOperationAction'
import { operationTime } from './format'

export function CollectorJobsPage() {
  const [params, setParams] = useSearchParams()
  const action = useOperationAction()
  const inventory = useOperationsQuery('inventory-collector', [], inventoryApi.collectorStatus)
  const monitoring = useOperationsQuery('monitoring-collector', [], monitoringApi.collectorStatus)
  const metrics = useOperationsQuery('metric-collector', [], monitoringApi.metricCollectorStatus)
  const query = useOperationsQuery(
    'jobs',
    [params.toString()],
    (signal) => operationsApi.jobs(params, signal),
    {
      pollWhile: (data) =>
        Boolean(data?.jobs.some((job) => job.status === 'pending' || job.status === 'running')),
    },
  )
  function move(start: number) {
    const next = new URLSearchParams(params)
    next.set('start', String(start))
    setParams(next)
  }
  return (
    <>
      <ConsoleWorkerHealth />
      <section className="collector-start" aria-labelledby="collector-start-heading">
        <div>
          <h2 id="collector-start-heading">Collect Portal endpoint health</h2>
          <p>
            Run the public Portal health and Sharing API probes, and save the measured observations
            with a step-by-step operation record.
          </p>
          <p className="muted">
            Collector status describes the run. Read its collected checks to assess the observed
            environment health.
          </p>
        </div>
        <button
          className="button button-primary"
          disabled={action.busy}
          onClick={() => void action.run(operationsApi.runHealth)}
        >
          <Play size={16} />
          {action.busy ? 'Queuing collector…' : 'Run health collector'}
        </button>
      </section>
      <section className="collector-start" aria-labelledby="inventory-collector-heading">
        <div>
          <h2 id="inventory-collector-heading">Collect Enterprise inventory</h2>
          <p>
            Use the separately configured backend identity to collect the same catalogs and
            observations as an interactive inspection. The worker saves a private snapshot and
            records each outbound step.
          </p>
          <p className="muted">
            {inventory.data?.message ?? 'Checking backend collector configuration…'}
          </p>
        </div>
        <button
          className="button button-primary"
          disabled={action.busy || !inventory.data?.available}
          onClick={() => void action.run(operationsApi.runInventory)}
        >
          <Play size={16} />
          Run inventory collector
        </button>
      </section>
      <OperationsState loading={false} error={inventory.error} />
      <BackendCollectionStart
        kind="monitoring"
        available={Boolean(monitoring.data?.available)}
        message={
          monitoring.error
            ? 'Monitoring collector status could not be read. Reload this page to try again.'
            : (monitoring.data?.message ?? 'Checking monitoring collector configuration…')
        }
        busy={action.busy}
        onRun={() => void action.run(operationsApi.runMonitoring)}
      />
      <OperationsState loading={false} error={monitoring.error} />
      <BackendCollectionStart
        kind="metrics"
        available={Boolean(metrics.data?.available)}
        message={
          metrics.error
            ? 'Metric collector status could not be read. Reload this page to try again.'
            : (metrics.data?.message ?? 'Checking metric collector configuration…')
        }
        busy={action.busy}
        onRun={() => void action.run(operationsApi.runMetrics)}
      />
      <OperationsState loading={false} error={metrics.error} />
      <OperationsState loading={false} error={action.error} />
      <div className="section-heading">
        <h2>Recent collector runs</h2>
        <button
          className="button button-secondary"
          disabled={query.isFetching}
          onClick={() => void query.refetch()}
        >
          <RefreshCw size={16} /> Refresh runs
        </button>
      </div>
      <OperationsState
        loading={query.isPending}
        error={query.error}
        hasData={Boolean(query.data)}
      />
      {query.data ? (
        <>
          <CollectorJobList jobs={query.data.jobs} />
          <DirectoryPagination
            page={{ ...query.data, start: Number(params.get('start') ?? 1) }}
            count={query.data.jobs.length}
            busy={query.isFetching}
            label="Collector run pages"
            onMove={move}
          />
          <p className="check-meta">
            {query.data.scope} · Read {operationTime(query.data.checked_at)}
          </p>
        </>
      ) : null}
      <CollectorSchedules
        inventoryAvailable={Boolean(inventory.data?.available)}
        monitoringAvailable={Boolean(monitoring.data?.available)}
        metricsAvailable={Boolean(metrics.data?.available)}
      />
    </>
  )
}
