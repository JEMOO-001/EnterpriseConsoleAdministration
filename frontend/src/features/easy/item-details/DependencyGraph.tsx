import { memo, type CSSProperties } from 'react'
import { Link } from 'react-router-dom'
import { TypeBadge } from '../easy-kit'
import {
  reachSummary,
  structureSummary,
  type GraphEdge,
  type GraphNodeStatus,
  type PlacedNode,
  type ReachGraph,
  type StructureGraph,
} from './graph-model'

/**
 * Animated dependency graph for the item details page. Two views:
 * 1. How the items connect — structural edges, always green, pulses flowing.
 * 2. What one user can reach — user → each item; a broken edge cuts halfway
 *    with a pulsing red ✕ at the break.
 *
 * The animation is declarative (SMIL `<animateMotion>` inside the SVG), so
 * React renders once and never re-renders for the motion. Reduced motion is
 * honoured in CSS: pulses hide and the ✕ stops blinking.
 * Nodes are real HTML (links where the node is an item) over an SVG that
 * only draws the edges; a visually-hidden table carries the same facts for
 * screen readers, and a plain list replaces the canvas on narrow screens.
 */

export type GraphViewState = 'loading' | 'error' | 'ready' | 'idle' | 'signed-out'

export function DependencyGraph({
  structure,
  structureState,
  rootTitle,
  reach,
  reachState,
  traceUsername,
  verdictLine,
  onRetryStructure,
  onRetryReach,
}: {
  structure: StructureGraph | undefined
  structureState: GraphViewState
  rootTitle: string
  reach: ReachGraph | undefined
  reachState: GraphViewState
  traceUsername: string
  verdictLine: string | null
  /** Re-runs the dependencies read after a failed one. */
  onRetryStructure: () => void
  /** Re-runs the user trace after a failed one. */
  onRetryReach: () => void
}) {
  return (
    <section className="easy-card easy-detail-graph" aria-label="Dependency graph">
      <h2>Dependency graph</h2>
      <div className="graph-view">
        <h3>1 · How the items connect</h3>
        {structureState === 'loading' ? (
          <div
            className="easy-skeleton easy-skeleton-graph"
            aria-busy="true"
            aria-label="Loading dependencies"
          />
        ) : structureState === 'error' ? (
          <div>
            <p className="easy-error">The dependencies could not be loaded.</p>
            <p>
              <button
                type="button"
                className="easy-button easy-button-secondary"
                onClick={onRetryStructure}
              >
                Try again
              </button>
            </p>
          </div>
        ) : structure ? (
          <>
            <GraphCanvas
              mode="structure"
              nodes={structure.nodes}
              edges={structure.edges}
              width={structure.width}
              height={structure.height}
              summary={structureSummary(structure, rootTitle)}
              note={
                structure.unresolvedUrlCount > 0
                  ? `${structure.unresolvedUrlCount} service address${structure.unresolvedUrlCount === 1 ? '' : 'es'} ${structure.unresolvedUrlCount === 1 ? 'was' : 'were'} not checked — no matching Portal item was found, so ${structure.unresolvedUrlCount === 1 ? 'its' : 'their'} status is Not checked. The address itself was never contacted: that is neither OK nor an issue, we simply do not know.`
                  : null
              }
            />
            {structure.truncated > 0 ? (
              <p>
                {structure.truncated} more{' '}
                {structure.truncated === 1 ? 'dependency' : 'dependencies'} not drawn.
              </p>
            ) : null}
          </>
        ) : (
          <p>No dependencies recorded.</p>
        )}
      </div>
      <div className="graph-view">
        <h3>2 · What {traceUsername ? traceUsername : 'a user'} can reach</h3>
        {reachState === 'signed-out' ? (
          <p>
            <Link to="/signin">Sign in to Portal</Link> to inspect group sharing and investigate
            access.
          </p>
        ) : reachState === 'idle' ? (
          <p>Pick a user below to see what they can reach.</p>
        ) : reachState === 'loading' ? (
          <div
            className="easy-skeleton easy-skeleton-graph"
            aria-busy="true"
            aria-label="Loading reach"
          />
        ) : reachState === 'error' ? (
          <div>
            <p className="easy-error">The reach check could not be loaded.</p>
            <p>
              <button
                type="button"
                className="easy-button easy-button-secondary"
                onClick={onRetryReach}
              >
                Try again
              </button>
            </p>
          </div>
        ) : reach ? (
          <>
            <GraphCanvas
              mode="reach"
              nodes={reach.nodes}
              edges={reach.edges}
              width={reach.width}
              height={reach.height}
              summary={reachSummary(reach)}
              note={
                reach.adminOverride
                  ? `${reach.username} is a Portal Administrator and can reach items regardless of sharing. The sharing route is shown for reference only.`
                  : reach.unresolvedUrlCount > 0
                    ? `${reach.unresolvedUrlCount} service address${reach.unresolvedUrlCount === 1 ? '' : 'es'} ${reach.unresolvedUrlCount === 1 ? 'was' : 'were'} not checked — no matching Portal item was found, so ${reach.unresolvedUrlCount === 1 ? 'its' : 'their'} access is Not checked. The address itself was never contacted: that is neither OK nor an issue, we simply do not know.`
                    : null
              }
            />
            {verdictLine ? <p className="easy-detail-verdict">{verdictLine}</p> : null}
          </>
        ) : (
          <p>No reach information for this user.</p>
        )}
      </div>
    </section>
  )
}

/**
 * One status vocabulary everywhere on this page — Responding / Blocked /
 * Not checked — coloured pill plus word, the same in the graph, its tables
 * and the investigation list. Not checked means the Console never
 * contacted the thing: checked and answering is Responding, checked and
 * not answering is Blocked, never contacted is Not checked — neither OK
 * nor an issue.
 */
const statusWords: Record<GraphNodeStatus, string> = {
  ok: 'Responding',
  broken: 'Blocked',
  unknown: 'Not checked',
}

const legendItems: Record<
  'structure' | 'reach',
  { swatch: string; text: string; className: string }[]
> = {
  structure: [
    { swatch: '—', text: 'contains', className: 'graph-legend-ok' },
    { swatch: '●', text: 'Responding — checked, it answers', className: 'graph-legend-ok' },
    {
      swatch: '●',
      text: 'Blocked — checked, it does not answer',
      className: 'graph-legend-broken',
    },
    { swatch: '●', text: 'Not checked — never contacted', className: 'graph-legend-unknown' },
  ],
  reach: [
    {
      swatch: '—',
      text: 'Solid green line: Responding — checked, it answers',
      className: 'graph-legend-ok',
    },
    {
      swatch: '- -',
      text: 'Red dashed line: Blocked — checked, it does not answer',
      className: 'graph-legend-broken',
    },
    {
      swatch: '···',
      text: 'Grey dotted line: Not checked — never contacted',
      className: 'graph-legend-unknown',
    },
  ],
}

const GraphCanvas = memo(function GraphCanvas({
  mode,
  nodes,
  edges,
  width,
  height,
  summary,
  note,
}: {
  mode: 'structure' | 'reach'
  nodes: PlacedNode[]
  edges: GraphEdge[]
  width: number
  height: number
  summary: string
  note?: string | null
}) {
  // The edge label ("contains") is one relationship, not one pill per
  // edge: identical labels share a midpoint column and stack on top of
  // each other, so render each distinct label once and explain the rest
  // in the legend below.
  const shownLabels = edges.filter(
    (edge, index) => edge.label && edges.findIndex((other) => other.label === edge.label) === index,
  )
  return (
    <div className="graph-wrap">
      <details className="graph-details" open>
        <summary className="graph-details-summary">Diagram — select to hide or show</summary>
        <div
          className="graph-canvas"
          style={{ aspectRatio: `${width} / ${height}` } as CSSProperties}
        >
          <svg
            className="graph-svg"
            viewBox={`0 0 ${width} ${height}`}
            role="img"
            aria-label={summary}
          >
            <title>{summary}</title>
            {edges.map((edge) => (
              <g key={edge.id}>
                <path
                  id={edge.id}
                  d={edge.d}
                  className={`graph-edge graph-edge-${edge.state}`}
                  fill="none"
                />
                {edge.remainderD ? (
                  <path
                    d={edge.remainderD}
                    className="graph-edge graph-edge-remainder"
                    fill="none"
                  />
                ) : null}
                {edge.state === 'flowing' ? (
                  <>
                    <circle r="6" className="graph-pulse">
                      <animateMotion dur="2.4s" repeatCount="indefinite">
                        <mpath href={`#${edge.id}`} />
                      </animateMotion>
                    </circle>
                    <circle r="6" className="graph-pulse">
                      <animateMotion dur="2.4s" begin="-1.2s" repeatCount="indefinite">
                        <mpath href={`#${edge.id}`} />
                      </animateMotion>
                    </circle>
                  </>
                ) : null}
                {edge.cut ? (
                  <g className="graph-cut-x" transform={`translate(${edge.cut.x} ${edge.cut.y})`}>
                    <circle r="11" />
                    <text y="4.5" textAnchor="middle" aria-hidden="true">
                      ✕
                    </text>
                  </g>
                ) : null}
              </g>
            ))}
          </svg>
          {shownLabels.map((edge) =>
            edge.label && edge.labelPoint ? (
              <span
                key={`${edge.id}-label`}
                className="graph-edge-label"
                style={{
                  left: `${(edge.labelPoint.x / width) * 100}%`,
                  top: `${(edge.labelPoint.y / height) * 100}%`,
                }}
              >
                {edge.label}
              </span>
            ) : null,
          )}
          {nodes.map((node) => (
            <GraphNode key={node.key} node={node} width={width} height={height} />
          ))}
        </div>
      </details>
      <p className="graph-legend" aria-label="Diagram legend">
        {legendItems[mode].map((item) => (
          <span key={item.text} className={`graph-legend-item ${item.className}`}>
            <span aria-hidden="true">{item.swatch}</span> {item.text}
          </span>
        ))}
      </p>
      {note ? <p className="easy-detail-note">{note}</p> : null}
      <table className="easy-visually-hidden">
        <caption>{summary}</caption>
        <thead>
          <tr>
            <th scope="col">Item</th>
            <th scope="col">Type</th>
            <th scope="col">Status</th>
          </tr>
        </thead>
        <tbody>
          {/* The reach view's user node is the subject, not an item:
              listing it as a table row made portaladmin look like an
              item with Type "—" and Status "Not checked". */}
          {nodes
            .filter((node) => !node.subject)
            .map((node) => (
              <tr key={node.key}>
                <td>{node.title}</td>
                <td>{node.type ?? '—'}</td>
                <td>{statusWords[node.status]}</td>
              </tr>
            ))}
        </tbody>
      </table>
      <ul className="graph-list">
        {nodes
          .filter((node) => !node.subject)
          .map((node) => (
            <li key={node.key} className={`graph-list-row graph-list-${node.status}`}>
              <strong title={node.title}>{node.shortTitle}</strong>
              {node.type ? <TypeBadge type={node.type} /> : null}
              <span>{statusWords[node.status]}</span>
            </li>
          ))}
      </ul>
    </div>
  )
})

const GraphNode = memo(function GraphNode({
  node,
  width,
  height,
}: {
  node: PlacedNode
  width: number
  height: number
}) {
  const style = {
    left: `${(node.x / width) * 100}%`,
    top: `${(node.y / height) * 100}%`,
    width: `${(node.width / width) * 100}%`,
    height: `${(node.height / height) * 100}%`,
  } as CSSProperties
  const label = node.subject
    ? node.title
    : `${node.title}, ${node.type ?? 'item'}, ${statusWords[node.status]}`
  const titleSegments = node.shortTitle.split(' / ')
  const body = (
    <>
      {/* Column layout: the title gets the full node width on its own
          row, with the badge and status on a second row. The old row
          layout put dot + title + "Responding" + ✓ on one line, so the
          title had ~100px left and broke mid-word ("Permis sion",
          "Catego ry", "gis.co m") while the badge was clipped at the
          bottom edge. Titles wrap only at spaces and " / " boundaries,
          never mid-word (see .graph-node-title in easy.css). */}
      <span className="graph-node-top">
        <span className={`graph-node-dot graph-node-dot-${node.status}`} aria-hidden="true" />
        <span className="graph-node-main">
          <span className="graph-node-title" title={node.title}>
            {titleSegments.map((segment, index) => (
              <span key={index} className="graph-node-title-line">
                {segment}
                {index < titleSegments.length - 1 ? ' /' : ''}
              </span>
            ))}
          </span>
        </span>
      </span>
      <span className="graph-node-meta">
        {node.type ? <TypeBadge type={node.type} /> : <span />}
        <span className="graph-node-status-wrap">
          <span className={`graph-node-status graph-node-status-${node.status}`} aria-hidden="true">
            {statusWords[node.status]}
          </span>
          {node.subject ? null : (
            <span className={`graph-node-mark graph-node-mark-${node.status}`} aria-hidden="true">
              {node.status === 'ok' ? '✓' : node.status === 'broken' ? '✕' : '○'}
            </span>
          )}
        </span>
      </span>
    </>
  )
  const className = `graph-node graph-node-${node.status}${node.subject ? ' graph-node-subject' : ''}`
  return node.to ? (
    <Link to={node.to} className={className} style={style} aria-label={label}>
      {body}
    </Link>
  ) : (
    <div className={className} style={style} aria-label={label}>
      {body}
    </div>
  )
})
