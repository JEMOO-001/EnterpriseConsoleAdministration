import { useId } from 'react'
import { RequestState } from '../../components/RequestState'
import { ServiceLifecycleResults } from './ServiceLifecycleResults'
import { useServiceLifecycle } from './useServiceLifecycle'

export function ServiceLifecyclePanel({
  probe,
  source,
  blocked,
}: {
  probe: string
  source: string
  blocked: boolean
}) {
  const heading = useId()
  const help = useId()
  const lifecycle = useServiceLifecycle(probe, source, blocked)
  return (
    <section className="usage-series" aria-labelledby={heading}>
      <h3 id={heading}>Reported lifecycle markers</h3>
      <p id={help} className="operations-limits">
        Choose a configured service above, then read its reported creation, edit and start/stop
        events. Native event times are separate from the Console read time. Complete history,
        physical service continuity and the cause of a slowdown remain unverified.
      </p>
      <p className="operations-limits">
        FeatureServer services require an explicit administrative mapping and a currently enabled
        feature-service extension. Unmapped services are refused before contacting the Server.
        Mapped feature services display their administrative MapServer's markers; per-layer history
        remains unknown.
      </p>
      <form
        className="content-filters"
        onSubmit={(event) => {
          event.preventDefault()
          lifecycle.read()
        }}
      >
        <button
          className="button button-secondary"
          disabled={!lifecycle.canRead}
          aria-describedby={help}
        >
          {lifecycle.busy ? 'Reading service lifecycle…' : 'Read service lifecycle'}
        </button>
      </form>
      <RequestState
        loading={lifecycle.busy}
        error={lifecycle.error}
        hasData={Boolean(lifecycle.data)}
      />
      {!lifecycle.valid ? (
        <p className="operations-limits">
          A configured service selection is required for this read.
        </p>
      ) : null}
      {lifecycle.data ? <ServiceLifecycleResults result={lifecycle.data} /> : null}
    </section>
  )
}
