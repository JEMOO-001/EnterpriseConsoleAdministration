import { useId, useState } from 'react'
import type { ResourceHourReport } from '../../api/resource-table'
import {
  rankResourceRows,
  resourceMetricDefinitions,
  resourceMetricEvidence,
  type ResourceTableMetric,
  type ResourceTableStatistic,
} from './resource-table-rows'
import { ResourceTableDetails } from './ResourceTableDetails'

const PAGE_SIZE = 20
function StatisticCell({ item }: { item: ResourceTableStatistic }) {
  const labels = {
    complete: 'Complete hour',
    partial: 'Partial only',
    not_retained: 'No retained hour',
    invalid_evidence: 'Evidence not verified',
    not_currently_visible: 'Not currently visible',
  }
  return (
    <td>
      {item.value === null
        ? 'Unknown'
        : item.value.toLocaleString('en-US', { maximumSignificantDigits: 16 })}
      <p className="monitoring-filter-help">{labels[item.state]}</p>
    </td>
  )
}

export function ResourceTableResults({
  report,
  hourField,
  busy,
}: {
  report: ResourceHourReport
  hourField: string
  busy: boolean
}) {
  const [metric, setMetric] = useState<ResourceTableMetric>('RequestsFailed')
  const [mode, setMode] = useState<'all' | 'top'>('all')
  const [page, setPage] = useState(0)
  const [selected, setSelected] = useState('')
  const help = useId()
  const ranked = rankResourceRows(report.rows, metric)
  const eligible = ranked.filter((item) => item.rank !== null)
  const shown = mode === 'top' ? eligible.slice(0, 10) : ranked
  const pages = Math.max(1, Math.ceil(shown.length / PAGE_SIZE))
  const currentPage = Math.min(page, pages - 1)
  const rows = shown.slice(currentPage * PAGE_SIZE, (currentPage + 1) * PAGE_SIZE)
  const detail = report.rows.find((row) => row.resource_ref === selected)
  return (
    <>
      <div className="content-filters monitoring-source-form">
        <label>
          Rank complete hours by
          <select
            value={metric}
            disabled={busy}
            onChange={(event) => {
              setMetric(event.target.value as ResourceTableMetric)
              setPage(0)
            }}
          >
            {resourceMetricDefinitions.map((item) => (
              <option key={item.metric} value={item.metric}>
                {item.label}
              </option>
            ))}
          </select>
        </label>
        <label>
          Resources to show
          <select
            value={mode}
            disabled={busy}
            onChange={(event) => {
              setMode(event.target.value as 'all' | 'top')
              setPage(0)
            }}
          >
            <option value="all">All returned resources</option>
            <option value="top">
              {metric === 'RequestAvgResponseTime'
                ? 'Slowest 10 complete hours'
                : 'Top 10 complete hours'}
            </option>
          </select>
        </label>
        <button
          type="button"
          className="button button-secondary"
          disabled={busy}
          onClick={() => {
            setMetric('RequestAvgResponseTime')
            setMode('top')
            setPage(0)
          }}
        >
          Show slowest 10
        </button>
      </div>
      <p id={help} className="monitoring-filter-help">
        {eligible.length} of {report.rows.length} returned resources have complete retained evidence
        for this ranking. {report.rows.length - eligible.length} remain unranked. Top 10 excludes
        those unranked resources; All keeps them visible. Ties use the private resource reference.
        Rows may overlap and must not be added together.
      </p>
      {rows.length ? (
        <div
          className="table-scroll"
          role="region"
          tabIndex={0}
          aria-label="Completed-hour resources"
          aria-describedby={help}
        >
          <table className="probe-table usage-points-table hour-evidence-table">
            <caption>
              Descending complete values within this report's returned resources; full site coverage
              and continuity remain unknown.
            </caption>
            <thead>
              <tr>
                <th scope="col">Rank</th>
                <th scope="col">Resource reference</th>
                {resourceMetricDefinitions.map((item) => (
                  <th scope="col" key={item.metric}>
                    {item.label} ({item.unit})
                  </th>
                ))}
                <th scope="col">Evidence</th>
              </tr>
            </thead>
            <tbody>
              {rows.map(({ row, rank }) => (
                <tr key={row.resource_ref}>
                  <td>{rank ?? 'Unranked'}</td>
                  <th scope="row">{row.resource_ref}</th>
                  {resourceMetricDefinitions.map((definition) => (
                    <StatisticCell
                      key={definition.metric}
                      item={resourceMetricEvidence(row, definition.metric)}
                    />
                  ))}
                  <td>
                    <button
                      type="button"
                      className="button button-secondary"
                      disabled={busy}
                      aria-pressed={selected === row.resource_ref}
                      onClick={() => setSelected(row.resource_ref)}
                    >
                      View evidence<span className="sr-only"> for {row.resource_ref}</span>
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <section className="empty-state">
          <h4>{mode === 'top' ? 'No complete values to rank' : 'No current resources returned'}</h4>
          <p>
            {mode === 'top'
              ? 'Choose All returned resources to browse partial or unknown evidence.'
              : 'This bounded report did not establish any supported current resource statistics. Review its scope or choose another report.'}
          </p>
        </section>
      )}
      {pages > 1 ? (
        <nav className="pagination" aria-label="Resource table pages">
          <button
            className="button button-secondary"
            disabled={busy || currentPage === 0}
            onClick={() => setPage(currentPage - 1)}
          >
            Previous
          </button>
          <span>
            Page {currentPage + 1} of {pages}
          </span>
          <button
            className="button button-secondary"
            disabled={busy || currentPage + 1 === pages}
            onClick={() => setPage(currentPage + 1)}
          >
            Next
          </button>
        </nav>
      ) : null}
      {detail ? (
        <ResourceTableDetails
          key={detail.resource_ref}
          row={detail}
          hourField={hourField}
          busy={busy}
        />
      ) : null}
    </>
  )
}
