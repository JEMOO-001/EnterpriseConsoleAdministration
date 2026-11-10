import { Link } from 'react-router-dom'
import type { DataValidationFacts, DataValidationStatus as Status } from '../../api/data-validation'
import { operationTime } from '../operations/format'
import { describeOutcome, describeProgress, factValue } from './data-validation-labels'

const associations: Record<DataValidationFacts['association'], string> = {
  not_applicable: 'Not applicable to this request',
  machine_listed: 'Listed by the Server',
  node_listed: 'Listed as a cluster node by the Server',
  reported_unavailable: 'Reported unavailable by the Server',
  not_listed: 'Not listed by the Server',
  withheld: 'Withheld: the response did not identify the selected machine safely',
}

function Fact({ term, value }: { term: string; value: string | null }) {
  if (value === null) return null
  return (
    <div>
      <dt>{term}</dt>
      <dd>{value}</dd>
    </div>
  )
}

export function DataValidationStatus({ status, target }: { status: Status; target: string }) {
  const facts = status.facts
  return (
    <div className="data-validation-status" role="status">
      <h4>Saved validation</h4>
      <p>
        <strong>{describeProgress(status)}</strong>
      </p>
      {status.state === 'settled' ? <p>{describeOutcome(status)}</p> : null}
      <dl className="operations-facts">
        <Fact term="Target" value={target} />
        <Fact term="Previewed" value={operationTime(status.created_at)} />
        <Fact term="Apply started" value={status.claimed_at && operationTime(status.claimed_at)} />
        <Fact
          term="Request intent recorded"
          value={status.intent_at && operationTime(status.intent_at)}
        />
        <Fact
          term="Response observed by the Console"
          value={status.observed_at && operationTime(status.observed_at)}
        />
        <Fact term="Saved" value={status.settled_at && operationTime(status.settled_at)} />
        <Fact
          term="Console wait"
          value={status.duration_ms === null ? null : `${status.duration_ms} ms`}
        />
      </dl>
      {facts ? (
        <>
          <h5>Reported by the Server</h5>
          <dl className="operations-facts">
            <Fact term="Acknowledgement" value={factValue(facts.acknowledgement)} />
            <Fact term="Selected machine" value={associations[facts.association]} />
            <Fact term="Role" value={factValue(facts.role)} />
            <Fact term="Machine status" value={factValue(facts.machine_status)} />
            <Fact term="Machine health" value={factValue(facts.machine_health)} />
            <Fact term="Store health" value={factValue(facts.store_health)} />
            <Fact term="Cluster status" value={factValue(facts.cluster_status)} />
          </dl>
          <p className="monitoring-filter-help">
            These are the Server's own reported values, not a Console health verdict. The time the
            Server sampled them is not reported. Store and cluster values do not describe the
            selected machine.
          </p>
        </>
      ) : null}
      <p>
        {status.preview_trace ? (
          <Link to={`/traces/${status.preview_trace}`}>Open preview trace</Link>
        ) : null}
        {status.preview_trace && status.apply_trace ? ' · ' : null}
        {status.apply_trace ? (
          <Link to={`/traces/${status.apply_trace}`}>Open request trace</Link>
        ) : null}
      </p>
    </div>
  )
}
