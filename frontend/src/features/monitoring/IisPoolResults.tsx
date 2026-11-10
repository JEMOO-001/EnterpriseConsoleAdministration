import {
  type IisPools,
  poolEvidenceText,
  poolRecycleText,
  poolStateText,
} from '../../api/host-iis-pools'
import { IisPoolGuide } from './IisPoolCaptures'

/** One row per configured pool; each value keeps its own reason when unknown. */
function IisPoolTable({ pools }: { pools: IisPools }) {
  return (
    <div className="table-scroll" role="region" tabIndex={0} aria-label="Application pool values">
      <table className="probe-table">
        <caption>Configured application pools on this agent host</caption>
        <thead>
          <tr>
            <th scope="col">Pool</th>
            <th scope="col">State</th>
            <th scope="col">Total recycles</th>
            <th scope="col">Evidence</th>
          </tr>
        </thead>
        <tbody>
          {pools.pools.map((item) => (
            <tr key={item.resource_id}>
              <th scope="row">
                <bdi>{item.label}</bdi>
              </th>
              <td>{poolStateText(item.state)}</td>
              <td>{poolRecycleText(item.recycles)}</td>
              <td>{poolEvidenceText(item)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

export function IisPoolResults({ pools }: { pools: IisPools | null }) {
  return (
    <section className="monitoring-evidence" aria-label="IIS application pools">
      <h3>IIS application pools</h3>
      {pools ? (
        <>
          <p className="monitoring-meta">
            Agent read: {new Date(pools.checked_at).toLocaleString()} · {pools.pools.length}{' '}
            configured {pools.pools.length === 1 ? 'pool' : 'pools'}
          </p>
          <IisPoolTable pools={pools} />
        </>
      ) : (
        <p>Application pools were not reported in this result.</p>
      )}
      <p>
        Pool state does not prove the web application works, and unknown values were not verified.
      </p>
      <IisPoolGuide />
    </section>
  )
}
