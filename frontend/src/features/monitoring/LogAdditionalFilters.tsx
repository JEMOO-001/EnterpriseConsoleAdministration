import type { MonitoringSource } from '../../api/monitoring'
import { LogCodeFilter } from './LogCodeFilter'

export function LogAdditionalFilters({ kind }: { kind: MonitoringSource['kind'] }) {
  const remote = kind === 'portal' || kind === 'server'
  return (
    <details className="monitoring-filter-details">
      <summary>Additional filters</summary>
      <div>
        {kind === 'portal' || kind === 'server' ? <LogCodeFilter kind={kind} /> : null}
        {remote ? (
          <>
            <label>
              Machine
              <input name="machine" maxLength={128} />
            </label>
            <label>
              Service
              <input name="service" maxLength={256} />
            </label>
            <label>
              Portal username
              <input name="user" maxLength={128} />
            </label>
          </>
        ) : null}
        {kind !== 'iis' ? (
          <label>
            {kind === 'console' ? 'Console trace ID' : 'Request ID'}
            <input
              name="request_id"
              maxLength={kind === 'console' ? 32 : 64}
              pattern={kind === 'console' ? '[a-fA-F0-9]{32}' : '[a-zA-Z0-9_-]*'}
            />
          </label>
        ) : null}
        {remote ? (
          <label>
            Component
            <select name="component" defaultValue="">
              <option value="">Any supported component</option>
              {(kind === 'portal'
                ? ['SHARING', 'PORTAL ADMIN', 'PORTAL']
                : ['ADMIN', 'REST', 'SERVER', 'SOAP', 'DATA STORE']
              ).map((value) => (
                <option key={value}>{value}</option>
              ))}
            </select>
          </label>
        ) : null}
        <label>
          Diagnostic text
          <input name="text" maxLength={120} aria-describedby="log-text-help" />
        </label>
      </div>
      <p id="log-text-help">
        Text searches match safe diagnostic wording. Original messages are withheld.
        {kind === 'console' ? ' Trace IDs identify your own recorded Console operations.' : ''}
      </p>
    </details>
  )
}
