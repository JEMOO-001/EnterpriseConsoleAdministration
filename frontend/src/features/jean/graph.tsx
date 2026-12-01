import type { DependencyReport } from '../../api/content-types'
import { Tag } from './kit'
import { ItemName } from './item-name'

export type Finding = 'sharing_allows' | 'sharing_blocks' | 'unknown'
const WORD: Record<Finding, string> = {
  sharing_allows: 'Allowed',
  sharing_blocks: 'Blocked',
  unknown: 'Unknown',
}
const TONE: Record<Finding, 'ok' | 'bad' | 'warn'> = {
  sharing_allows: 'ok',
  sharing_blocks: 'bad',
  unknown: 'warn',
}
const CHIP: Record<Finding, string> = {
  sharing_allows: 'j-chip-ok',
  sharing_blocks: 'j-chip-bad',
  unknown: 'j-chip-warn',
}
const ORDER: Record<Finding, number> = { sharing_allows: 0, sharing_blocks: 1, unknown: 2 }

/**
 * The graph, without drawn lines. Portal's answer is a tree, so the view is built from the
 * tree itself: one block per distance from the item, and each block wraps into as many chips
 * as the data needs. Nothing crosses because nothing is drawn between nodes; being in a block
 * is the connection, and the block header says what the distance means. With 6 links it is
 * three short rows; with 60 it is three full blocks. Same layout either way.
 */
export function ConnectionGraph({
  report,
  findings,
}: {
  report: DependencyReport
  findings: Record<string, Finding>
}) {
  const nodes = report.nodes.slice(0, 60)
  const levels = new Map<number, typeof nodes>()
  for (const node of nodes) levels.set(node.depth, [...(levels.get(node.depth) ?? []), node])
  const depths = [...levels.keys()].sort((a, b) => a - b)
  return (
    <div className="j-graph">
      {depths.map((depth) => {
        const list = [...(levels.get(depth) ?? [])].sort((a, b) => {
          const order = ORDER[findings[a.key] ?? 'unknown'] - ORDER[findings[b.key] ?? 'unknown']
          return order || (a.item?.title ?? a.target).localeCompare(b.item?.title ?? b.target)
        })
        const allowed = list.filter((node) => (findings[node.key] ?? 'unknown') === 'sharing_allows').length
        return (
          <section className="j-graph-level" key={depth}>
            <header className="j-graph-head">
              <h3>
                {depth === 0
                  ? 'The item'
                  : depth === 1
                    ? 'Linked to it directly'
                    : `Linked through ${depth - 1} step${depth > 2 ? 's' : ''}`}
              </h3>
              <span className="j-muted">
                {list.length} {list.length === 1 ? 'thing' : 'things'}
                {depth > 0 ? ` · ${allowed} allowed` : ''}
              </span>
            </header>
            <div className="j-graph-chips">
              {list.map((node) => {
                const finding = findings[node.key] ?? 'unknown'
                return (
                  <article className={`j-graph-chip ${CHIP[finding]}`} key={node.key}>
                    <ItemName title={node.item?.title ?? node.target} type={node.item?.item_type} />
                    <Tag tone={TONE[finding]}>{WORD[finding]}</Tag>
                  </article>
                )
              })}
            </div>
          </section>
        )
      })}
      {report.nodes.length > nodes.length ? (
        <p className="j-muted">
          Showing the first {nodes.length} of {report.nodes.length}. Use List for the rest.
        </p>
      ) : null}
    </div>
  )
}
