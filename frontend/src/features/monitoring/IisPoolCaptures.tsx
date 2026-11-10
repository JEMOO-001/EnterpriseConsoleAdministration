import {
  type IisPools,
  poolEvidenceText,
  poolRecycleText,
  poolStateText,
} from '../../api/host-iis-pools'

/** Short reading guidance; detailed native contracts stay in the feature documentation. */
export function IisPoolGuide() {
  return (
    <details>
      <summary>How to read application pool values</summary>
      <ul className="scope-list">
        <li>
          State is what the host reported for the pool at this read. It does not prove that the web
          application or Web Adaptor responds.
        </li>
        <li>
          The recycle total is a running count kept by the host. It can reset, for example when IIS
          restarts, so no rate or trend is shown.
        </li>
        <li>
          Unknown means the value was not verified at this read; it never means stopped or zero.
        </li>
        <li>Pool names are labels chosen in the agent configuration.</li>
      </ul>
    </details>
  )
}

/** Compact retained summary; each capture keeps its own captured labels and reasons. */
export function IisPoolCaptureList({ pools }: { pools: IisPools | null }) {
  if (!pools) return <p>Application pools: not reported in this capture.</p>
  return (
    <ul className="scope-list" aria-label="Retained application pools">
      {pools.pools.map((item) => (
        <li key={item.resource_id}>
          <bdi>{item.label}</bdi> · {poolStateText(item.state)} · recycles{' '}
          {poolRecycleText(item.recycles)} · {poolEvidenceText(item)}
        </li>
      ))}
    </ul>
  )
}
