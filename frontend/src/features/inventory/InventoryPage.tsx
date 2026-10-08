import { useState } from 'react'
import { RefreshCw } from 'lucide-react'
import { inventoryApi, type InventoryCategory } from '../../api/inventory'
import { OperationsState } from '../operations/OperationsState'
import { useOperationsQuery } from '../operations/useOperationsQuery'
import { operationTime } from '../operations/format'
import { InventoryResources } from './InventoryResources'
import { InventoryCatalogs } from './InventoryCatalogs'

export function InventoryPage({
  title,
  categories,
}: {
  title: string
  categories: InventoryCategory[]
}) {
  const [search, setSearch] = useState('')
  const latest = useOperationsQuery('inventory', [], inventoryApi.latest)
  // Discovery runs only through the explicit action; route visits read the stored snapshot.
  const inspection = useOperationsQuery('inventory-run', [], inventoryApi.inspect, { valid: false })
  const current = inspection.data
  const saved = latest.data
  const report =
    current && (!saved || Date.parse(current.checked_at) >= Date.parse(saved.checked_at))
      ? current
      : saved
  const resources =
    report?.resources.filter(
      (resource) =>
        categories.includes(resource.category) &&
        `${resource.name} ${resource.target}`.toLowerCase().includes(search.toLowerCase()),
    ) ?? []
  const catalogs = report?.catalogs.filter((catalog) => categories.includes(catalog.category)) ?? []
  return (
    <>
      <div className="section-heading">
        <h2>{title}</h2>
        <button
          className="button button-primary"
          disabled={inspection.isFetching || latest.isFetching}
          onClick={() => void inspection.refetch()}
        >
          <RefreshCw size={16} />
          {inspection.isFetching ? 'Inspecting environment…' : 'Inspect environment'}
        </button>
      </div>
      <p className="inventory-action-scope">
        One inspection updates every inventory section. It uses your current account, records each
        request, and saves a private snapshot. Allow up to 90 seconds.
      </p>
      <OperationsState
        loading={latest.isPending || inspection.isFetching}
        error={inspection.error ?? latest.error}
        hasData={Boolean(report)}
      />
      {report ? (
        <>
          <p className="inventory-meta">
            Observed {operationTime(report.checked_at)} · {report.duration_ms} ms ·{' '}
            {report.request_count} checks · {report.scope}
          </p>
          {report.limited ? (
            <div className="inspection-warning" role="status">
              This inspection reached a limit. Completed observations are retained; omitted
              resources remain unknown.
            </div>
          ) : null}
          <div className="content-filters">
            <label>
              Find an observed resource
              <input
                value={search}
                onChange={(event) => setSearch(event.target.value)}
                placeholder="Resource name or configured target"
              />
            </label>
          </div>
          <InventoryResources resources={resources} />
          <InventoryCatalogs catalogs={catalogs} />
          <section className="inspection-limitations">
            <h3>Inspection scope</h3>
            <ul>
              {report.limitations.map((note) => (
                <li key={note}>{note}</li>
              ))}
            </ul>
          </section>
        </>
      ) : !latest.isPending && !inspection.isFetching && !latest.error && !inspection.error ? (
        <section className="empty-state">
          <h3>No saved inventory yet</h3>
          <p>
            Inspect the environment to discover resources visible to your account. Internal server
            and gateway destinations must first be configured on the backend.
          </p>
        </section>
      ) : null}
    </>
  )
}
