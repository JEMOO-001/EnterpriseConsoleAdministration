import { useEffect, useMemo, useRef, useState } from 'react'
import type { DependencyReport } from '../../api/content-types'
import type { Explained } from './access-status'
import { ItemName } from './item-name'

export type Finding = 'sharing_allows' | 'sharing_blocks' | 'unknown'

const CARD_W = 210
const CARD_H = 56
const GAP_X = 64
const GAP_Y = 8
const LINE = {
  seen: '#1f7a44',
  not_seen: '#c62828',
  unknown: '#b08968',
} as const

/**
 * Compact left-to-right tree on one screen. The item sits on the left of what it uses, and what it
 * uses fans out to the right, level by level, joined by curved lines. The line and the card edge
 * carry the answer: green means this person can see it, red means they cannot (click it to open
 * the Share popup), dashed brown means the Console could not tell and the card says why.
 */
export function ConnectionGraph({
  report,
  statuses,
  onShare,
}: {
  report: DependencyReport
  statuses: Record<string, Explained>
  onShare?: (key: string) => void
}) {
  const nodes = useMemo(() => report.nodes.slice(0, 80), [report.nodes])
  const layout = useMemo(() => buildLayout(nodes, report.edges), [nodes, report.edges])
  const box = useRef<HTMLDivElement>(null)
  const [scale, setScale] = useState(1)

  // Shrink a little when the tree is wider or taller than the frame, never below a readable size.
  useEffect(() => {
    const width = box.current?.clientWidth ?? 0
    if (!width) return
    const fit = Math.min(1, (width - 16) / layout.canvas.w, 620 / layout.canvas.h)
    setScale(Number(Math.max(0.62, fit).toFixed(2)))
  }, [layout.canvas.w, layout.canvas.h])

  const statusOf = (key: string): Explained =>
    statuses[key] ?? {
      status: 'unknown',
      word: 'Cannot tell',
      reason: 'The Console did not report this link.',
      short: 'not checked',
    }

  return (
    <div className="j-cgraph">
      <div className="j-cgraph-heads" aria-hidden="true">
        <span>◀ Uses this item</span>
        <span>This item uses ▶</span>
      </div>
      <div ref={box} className="j-cgraph-view">
        <div style={{ width: layout.canvas.w * scale, height: layout.canvas.h * scale }}>
          <div
            className="j-cgraph-stage"
            style={{ width: layout.canvas.w, height: layout.canvas.h, transform: `scale(${scale})` }}
          >
            <svg className="j-cgraph-lines" width={layout.canvas.w} height={layout.canvas.h} aria-hidden="true">
              {layout.links.map((link) => {
                const status = statusOf(link.to).status
                const mid = (link.x1 + link.x2) / 2
                return (
                  <path
                    key={`${link.from}-${link.to}`}
                    d={`M${link.x1},${link.y1} C${mid},${link.y1} ${mid},${link.y2} ${link.x2},${link.y2}`}
                    fill="none"
                    stroke={LINE[status]}
                    strokeWidth={2.5}
                    strokeDasharray={status === 'unknown' ? '7 6' : undefined}
                    strokeLinecap="round"
                    opacity={0.8}
                  />
                )
              })}
            </svg>
            {nodes.map((node) => {
              const at = layout.positions.get(node.key)
              if (!at) return null
              const status = statusOf(node.key)
              const isRoot = node.key === layout.rootKey
              const clickable = !isRoot && status.status === 'not_seen' && Boolean(onShare)
              const cls = `j-cgraph-node j-cgraph-${isRoot ? 'root' : status.status}${clickable ? ' j-cgraph-click' : ''}`
              const body = (
                <>
                  <span className="j-cgraph-name">
                    <ItemName title={node.item?.title ?? node.target} type={node.item?.item_type} />
                  </span>
                  <span className={`j-cgraph-word j-cgraph-word-${status.status}`}>
                    {isRoot ? 'This item' : clickable ? 'Share…' : status.word}
                  </span>
                </>
              )
              return clickable ? (
                <button
                  key={node.key}
                  type="button"
                  className={cls}
                  style={{ left: at.x, top: at.y }}
                  title={status.reason}
                  onClick={() => onShare?.(node.key)}
                >
                  {body}
                </button>
              ) : (
                <article key={node.key} className={cls} style={{ left: at.x, top: at.y }} title={status.reason}>
                  {body}
                </article>
              )
            })}
          </div>
        </div>
      </div>
      <div className="j-cgraph-legend">
        <span><i className="j-dot j-dot-seen" /> can see</span>
        <span><i className="j-dot j-dot-not" /> cannot see (click to fix)</span>
        <span><i className="j-dot j-dot-unknown" /> cannot tell (dashed, the card says why)</span>
        {report.nodes.length > nodes.length ? (
          <span className="j-muted">Showing the first {nodes.length} of {report.nodes.length}.</span>
        ) : null}
      </div>
    </div>
  )
}

function buildLayout(nodes: DependencyReport['nodes'], edges: DependencyReport['edges']) {
  const root = nodes.find((node) => node.depth === 0) ?? nodes[0]
  const known = new Set(nodes.map((node) => node.key))
  const children = new Map<string, string[]>()
  const seen = new Set<string>()
  for (const edge of edges) {
    if (!known.has(edge.source) || !known.has(edge.target) || seen.has(edge.target) || edge.target === root?.key) continue
    seen.add(edge.target)
    children.set(edge.source, [...(children.get(edge.source) ?? []), edge.target])
  }
  // Anything with no recorded parent hangs off the item itself.
  for (const node of nodes) {
    if (root && node.key !== root.key && !seen.has(node.key)) {
      children.set(root.key, [...(children.get(root.key) ?? []), node.key])
    }
  }
  const positions = new Map<string, { x: number; y: number }>()
  const rootKey = root?.key ?? ''
  if (!root) return { positions, links: [], canvas: { w: CARD_W, h: CARD_H }, rootKey }

  let row = 0
  let maxDepth = 0
  const place = (key: string, depth: number, trail: Set<string>): number => {
    maxDepth = Math.max(maxDepth, depth)
    const kids = (children.get(key) ?? []).filter((k) => !trail.has(k))
    let y: number
    if (kids.length === 0) {
      y = row * (CARD_H + GAP_Y)
      row += 1
    } else {
      const next = new Set(trail).add(key)
      const ys = kids.map((k) => place(k, depth + 1, next))
      y = (ys[0] + ys[ys.length - 1]) / 2
    }
    positions.set(key, { x: depth * (CARD_W + GAP_X), y })
    return y
  }
  place(root.key, 0, new Set())

  // Centres, with a little room for the card half-size.
  const pos = new Map<string, { x: number; y: number }>()
  for (const [key, at] of positions) pos.set(key, { x: at.x + CARD_W / 2, y: at.y + CARD_H / 2 })
  const links = edges
    .filter((edge) => positions.has(edge.source) && positions.has(edge.target) && edge.target !== root.key)
    .map((edge) => {
      const from = pos.get(edge.source) as { x: number; y: number }
      const to = pos.get(edge.target) as { x: number; y: number }
      return { from: edge.source, to: edge.target, x1: from.x + CARD_W / 2, y1: from.y, x2: to.x - CARD_W / 2, y2: to.y }
    })
  const w = (maxDepth + 1) * CARD_W + maxDepth * GAP_X
  const h = Math.max(1, row) * (CARD_H + GAP_Y) - GAP_Y
  return { positions: pos, links, canvas: { w, h }, rootKey }
}
