import type { MetricKind } from '../../api/metric-history'
import type { UsageAssociationDestination } from '../../api/usage-associations'
import { RequestState } from '../../components/RequestState'
import { useUsageAssociations } from './useUsageAssociations'

const utcTime = (value: string) => value.replace('T', ' ').replace(/(?:Z|[+-]00:00)$/, ' UTC')

export function UsageAssociationsPanel({
  source,
  reportRef,
  resourceRef,
  busy,
  selectedKind,
  selectedSource,
  canSelect,
  onSelect,
}: {
  source: string
  reportRef: string
  resourceRef: string
  busy: boolean
  selectedKind: MetricKind
  selectedSource: string
  canSelect: (destination: UsageAssociationDestination) => boolean
  onSelect: (destination: UsageAssociationDestination) => void
}) {
  const associations = useUsageAssociations(source, reportRef, resourceRef)
  const result = associations.data
  const pending = busy || associations.busy
  const matches = result?.destinations.some(
    (destination) => destination.kind === selectedKind && destination.source === selectedSource,
  )
  return (
    <section className="usage-series" aria-labelledby="usage-associations-heading">
      <h4 id="usage-associations-heading">Configured source associations</h4>
      <p id="usage-associations-help" className="monitoring-intro">
        Read the current backend configuration for this report resource, limited to your current
        grants. An operator-configured relation is not proof of a dependency, a current physical
        target, a relation during the selected historical hour or the cause of a slowdown.
      </p>
      <form
        className="content-filters monitoring-source-form"
        onSubmit={(event) => {
          event.preventDefault()
          if (!busy) associations.read()
        }}
      >
        <button
          className="button button-secondary"
          disabled={pending || !associations.canRead}
          aria-describedby="usage-associations-help"
        >
          {associations.busy ? 'Reading configured associations…' : 'Read configured associations'}
        </button>
      </form>
      <RequestState
        loading={associations.busy}
        error={associations.error}
        hasData={Boolean(result)}
      />
      {result ? (
        <>
          <p className="monitoring-meta">
            Report visibility checked {utcTime(result.source_checked_at)}. Configuration read{' '}
            {utcTime(result.checked_at)}. Selecting a source below only changes the capture
            selector; use Read saved captures separately to read its retained evidence.
          </p>
          {result.destinations.length ? (
            <ul className="scope-list">
              {result.destinations.map((destination) => {
                const selected =
                  destination.kind === selectedKind && destination.source === selectedSource
                return (
                  <li key={`${destination.kind}:${destination.source}`}>
                    <button
                      type="button"
                      className="button button-secondary"
                      disabled={pending || !canSelect(destination)}
                      aria-pressed={selected}
                      onClick={() => {
                        if (!pending && canSelect(destination)) onSelect(destination)
                      }}
                    >
                      {selected ? 'Selected' : 'Choose'}{' '}
                      {destination.kind === 'host' ? 'Windows host' : 'database'}:{' '}
                      <bdi>{destination.source}</bdi>
                    </button>
                  </li>
                )
              })}
            </ul>
          ) : (
            <p>
              No configured or currently permitted source association was returned for this report
              resource.
            </p>
          )}
          <ul className="inspection-notes">
            {result.interpretation.map((note, index) => (
              <li key={`${index}-${note}`}>{note}</li>
            ))}
          </ul>
        </>
      ) : null}
      <p className="monitoring-filter-help">
        {matches
          ? 'The chosen capture source matches a current configured association for this report resource; its dependency and historical relation remain unverified.'
          : 'You can also choose any currently granted capture source manually below. Its relation to this report resource is unverified.'}
      </p>
    </section>
  )
}
