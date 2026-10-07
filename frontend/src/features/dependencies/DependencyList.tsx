import { useState } from 'react'
import { ChevronDown, ChevronUp, FileStack, Link2 } from 'lucide-react'
import { Link } from 'react-router-dom'
import type { DependencyNode, DependencyReport } from '../../api/content-types'
import { SharingBadge } from '../content/SharingBadge'

function ReferenceNode({ node, report }: { node: DependencyNode; report: DependencyReport }) {
  const [expanded, setExpanded] = useState(node.state !== 'observed')
  const parents = report.edges.filter((edge) => edge.target === node.key)
  const names = new Map(report.nodes.map((value) => [value.key, value.item?.title ?? value.target]))
  return (
    <li className="dependency-node">
      <div className="dependency-node-heading">
        {node.kind === 'item' ? <FileStack size={18} /> : <Link2 size={18} />}
        <div className="reference-name">
          <strong>{node.item?.title ?? node.target}</strong>
          <span className="table-secondary">
            {node.item?.item_type ??
              (node.kind === 'item' ? 'Unresolved Portal item' : 'Referenced URL')}{' '}
            · Depth {node.depth}
          </span>
        </div>
        <span className={`inspection-state state-${node.state}`}>
          {node.state === 'observed'
            ? 'Metadata observed'
            : node.state === 'unavailable'
              ? 'Inspection unavailable'
              : 'Unverified'}
        </span>
        <button
          className="text-button"
          aria-label={`Evidence for ${node.item?.title ?? node.target}`}
          aria-expanded={expanded}
          aria-controls={`node-${node.key}`}
          onClick={() => setExpanded(!expanded)}
        >
          Evidence{expanded ? <ChevronUp size={15} /> : <ChevronDown size={15} />}
        </button>
      </div>
      {expanded ? (
        <div id={`node-${node.key}`} className="dependency-evidence">
          <p>{node.message}</p>
          {node.item ? (
            <p>
              Sharing: <SharingBadge sharing={node.item.sharing} /> · Configuration:{' '}
              {node.data_status.replaceAll('_', ' ')}
            </p>
          ) : null}
          {parents.length ? (
            <ul>
              {parents.map((edge, index) => (
                <li key={`${edge.source}-${index}`}>
                  <span>Referenced by {names.get(edge.source)}</span>
                  <code>{edge.path}</code>
                </li>
              ))}
            </ul>
          ) : (
            <p className="muted">Inspection root</p>
          )}
          {node.kind === 'item' ? (
            <Link to={`/content/${node.target}`} className="text-button">
              Open item details
            </Link>
          ) : (
            <p className="muted">This URL was recorded, not fetched.</p>
          )}
        </div>
      ) : null}
    </li>
  )
}
export function DependencyList({ report }: { report: DependencyReport }) {
  return (
    <section aria-labelledby="dependency-results">
      <div className="section-heading reference-heading">
        <h2 id="dependency-results">Reference evidence</h2>
        <span className="muted">
          {report.nodes.length} nodes · {report.edges.length} links
        </span>
      </div>
      <ol className="dependency-list">
        {report.nodes.map((node) => (
          <ReferenceNode key={node.key} node={node} report={report} />
        ))}
      </ol>
    </section>
  )
}
