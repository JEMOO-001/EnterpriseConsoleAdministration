import type { DependencyReport } from '../../api/content-types'

export type Finding = 'sharing_allows' | 'sharing_blocks' | 'unknown'
const COLOR: Record<Finding, string> = { sharing_allows: '#2e7d32', sharing_blocks: '#c62828', unknown: '#9a8f7e' }
const WORD: Record<Finding, string> = { sharing_allows: 'allowed', sharing_blocks: 'blocked', unknown: 'unknown' }

/** Compact layered graph in plain SVG: columns are dependency depth, colour always comes with a word. */
export function ConnectionGraph({
  report,
  findings,
}: {
  report: DependencyReport
  findings: Record<string, Finding>
}) {
  const nodes = report.nodes.slice(0, 40)
  const columns = new Map<number, typeof nodes>()
  for (const node of nodes) columns.set(node.depth, [...(columns.get(node.depth) ?? []), node])
  const depths = [...columns.keys()].sort((a, b) => a - b)
  const colWidth = 230
  const rowHeight = 54
  const position = new Map<string, { x: number; y: number }>()
  let tallest = 1
  depths.forEach((depth, column) => {
    const list = columns.get(depth) ?? []
    tallest = Math.max(tallest, list.length)
    list.forEach((node, row) => position.set(node.key, { x: 20 + column * colWidth, y: 20 + row * rowHeight }))
  })
  const width = 40 + depths.length * colWidth
  const height = 40 + tallest * rowHeight
  return (
    <div style={{ overflowX: 'auto' }}>
      <svg role="img" aria-label="Connection graph" width={width} height={height}>
        {report.edges.map((edge, index) => {
          const a = position.get(edge.source)
          const b = position.get(edge.target)
          if (!a || !b) return null
          return <line key={index} x1={a.x + 190} y1={a.y + 18} x2={b.x} y2={b.y + 18} stroke="#cfc8bc" strokeWidth={2} />
        })}
        {nodes.map((node) => {
          const at = position.get(node.key)
          if (!at) return null
          const finding = findings[node.key] ?? 'unknown'
          const label = (node.item?.title ?? node.target).slice(0, 24)
          return (
            <g key={node.key} transform={`translate(${at.x},${at.y})`}>
              <rect width={190} height={38} rx={19} fill="#fff" stroke={COLOR[finding]} strokeWidth={2} />
              <text x={14} y={16} fontSize={12} fontWeight={700} fill="#1d1b19">
                {label}
              </text>
              <text x={14} y={30} fontSize={11} fill={COLOR[finding]}>
                {WORD[finding]}
              </text>
            </g>
          )
        })}
      </svg>
      {report.nodes.length > nodes.length ? <p className="j-muted">Showing the first 40 of {report.nodes.length}. Use List for all.</p> : null}
    </div>
  )
}
