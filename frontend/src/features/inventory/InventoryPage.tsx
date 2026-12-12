import { lazy, Suspense, useState, type ReactNode } from 'react'
import { RefreshCw } from 'lucide-react'
import { inventoryApi, type InventoryCategory } from '../../api/inventory'
import { OperationsState } from '../operations/OperationsState'
import { useOperationsQuery } from '../operations/useOperationsQuery'
import { operationTime } from '../operations/format'
import { InventoryCatalogs } from './InventoryCatalogs'

const InventoryResources = lazy(() =>
  import('./InventoryResources').then((module) => ({ default: module.InventoryResources })),
)

export function InventoryPage({
  title,
  categories,
  explainAbsentCatalogs = false,
  expectedCatalogs = [],
  children,
}: {
  title: string
  categories: InventoryCategory[]
  // For sections whose catalogs every current inspection registers: a saved report without
  // them is described as such instead of as an empty or failed section.
  explainAbsentCatalogs?: boolean
  // Catalogs every current inspection registers within a section that has other evidence: a
  // saved report without one gets a notice, so missing coverage never reads as a result.
  expectedCatalogs?: InventoryCategory[]
  // Section-specific explicit actions; they never run with the read-only inspection.
  children?: ReactNode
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
  const absent = expectedCatalogs.filter(
    (category) => !catalogs.some((catalog) => catalog.category === category),
  )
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
      {children}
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
          {absent.map((category) => (
            <div key={category} className="inspection-warning" role="status">
              This saved inspection has no {category.replaceAll('_', ' ')} coverage. Missing
              coverage is not an empty or passing result. Inspect the environment to request it with
              your current account.
            </div>
          ))}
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
          {catalogs.length || !explainAbsentCatalogs ? (
            <>
              <Suspense fallback={<p role="status">Loading resource evidence…</p>}>
                <InventoryResources resources={resources} />
              </Suspense>
              <InventoryCatalogs catalogs={catalogs} />
            </>
          ) : (
            <section className="empty-state">
              <h3>Observations for this section were not included in this saved inspection</h3>
              <p>Inspect the environment to request them with your current account.</p>
            </section>
          )}
          <section className="inspection-limitations">
            <h3>Inspection scope</h3>
            <ul>
              {report.limitations.map((note, index) => (
                <li key={`${index}-${note}`}>{note}</li>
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
