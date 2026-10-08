import type { InventoryCatalog } from '../../api/inventory'
import { InventoryObservation } from './InventoryObservation'

export function InventoryCatalogs({ catalogs }: { catalogs: InventoryCatalog[] }) {
  return (
    <section className="inventory-catalogs">
      <h3>Catalog visibility and completeness</h3>
      <p>These results describe what was listed. Resource health comes from its own check.</p>
      {catalogs.map((catalog, index) => (
        <details key={`${catalog.category}-${catalog.target}-${index}`}>
          <summary>
            {catalog.target} · {catalog.category.replaceAll('_', ' ')} ·{' '}
            {catalog.complete ? 'Complete within inspected scope' : 'Incomplete or not established'}{' '}
            · {catalog.count} observed
          </summary>
          <InventoryObservation observation={catalog.observation} />
        </details>
      ))}
    </section>
  )
}
