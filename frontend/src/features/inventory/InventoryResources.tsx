import type { InventoryResource } from '../../api/inventory'
import { StatusBadge } from '../../components/StatusBadge'
import { InventoryObservation } from './InventoryObservation'
import { resourceSummary } from './gateway-summary'

export function InventoryResources({ resources }: { resources: InventoryResource[] }) {
  if (!resources.length)
    return (
      <section className="empty-state">
        <h3>No resources observed in this section</h3>
        <p>
          The catalog evidence below distinguishes an empty visible catalog from a failed or
          unconfigured inspection.
        </p>
      </section>
    )
  return (
    <div className="table-scroll" tabIndex={0} aria-label="Inventory resources">
      <table className="probe-table inventory-table">
        <thead>
          <tr>
            <th>Resource</th>
            <th>Target</th>
            <th>Observed health</th>
            <th>Evidence</th>
          </tr>
        </thead>
        <tbody>
          {resources.map((resource) => {
            const summary = resourceSummary(resource)
            return (
              <tr key={resource.key}>
                <td>
                  <strong>{resource.name}</strong>
                  <span className="inventory-resource-kind">
                    {resource.category.replaceAll('_', ' ')}
                  </span>
                </td>
                <td>{resource.target}</td>
                <td>
                  <StatusBadge status={summary.health} />
                  {resource.category === 'gateways' ? (
                    <p className="check-meta">DNS, TLS and presented certificate only</p>
                  ) : null}
                  {summary.note ? <p className="check-meta">{summary.note}</p> : null}
                </td>
                <td>
                  <details>
                    <summary>Facts and checks for {resource.name}</summary>
                    <dl className="inventory-facts">
                      {Object.entries(resource.facts).map(([name, value]) => (
                        <div key={name}>
                          <dt>{name}</dt>
                          <dd>{value}</dd>
                        </div>
                      ))}
                    </dl>
                    {resource.observations.map((observation, index) => (
                      <InventoryObservation
                        key={`${observation.source}-${index}`}
                        observation={observation}
                      />
                    ))}
                  </details>
                </td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}
