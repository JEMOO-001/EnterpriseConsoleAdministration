import { useEffect, useMemo, useRef, useState } from 'react'
import type { DependencyReport } from '../../api/content-types'
import type { Explained } from './access-status'
import { ItemName } from './item-name'

export type Finding = 'sharing_allows' | 'sharing_blocks' | 'unknown'

const CARD_W = 184
const CARD_H = 70
const LINE = {
  seen: '#1f7a44',
  not_seen: '#c62828',
  unknown: '#b08968',
} as const

interface Placed {
  key: string
  x: number
  y: number
}

/**
 * A connected graph: the item in the middle, what it links to on a ring around it, and deeper
 * links on an outer ring, with the deeper ones kept in their parent's slice of the circle so the
 * lines stay short and do not cross. The line carries the answer: green means this person can see
 * it, red means they cannot, a dashed line means the Console could not tell and the card says why.
 * Cards are the same card as the list (name, type badge, status). Zoom and drag to pan.
 */
export function ConnectionGraph({
  report,
  statuses,
}: {
  report: DependencyReport
  statuses: Record<string, Explained>
}) {
  const nodes = useMemo(() => report.nodes.slice(0, 60), [report.nodes])
  const layout = useMemo(() => buildLayout(nodes, report.edges), [nodes, report.edges])
  const box = useRef<HTMLDivElement>(null)
  const [zoom, setZoom] = useState(1)
  const [pan, setPan] = useState({ x: 0, y: 0 })
  const drag = useRef<{ x: number; y: number; px: number; py: number } | null>(null)

  // Fit the whole graph into the frame on first paint and whenever the data changes size.
  useEffect(() => {
    const width = box.current?.clientWidth ?? 0
    const height = box.current?.clientHeight ?? 0
    if (!width || !height) return
    const fit = Math.min((width - 24) / layout.canvas.w, (height - 24) / layout.canvas.h, 1)
    // Open readable rather than fully zoomed out: the Fit button gives the whole picture.
    setZoom(Number(Math.max(0.55, fit).toFixed(2)))
    setPan({ x: 0, y: 0 })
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
      <div className="j-cgraph-tools">
        <button type="button" className="j-btn2" aria-label="Zoom in" onClick={() => setZoom((z) => Math.min(1.6, Number((z + 0.1).toFixed(2))))}>
          +
        </button>
        <button type="button" className="j-btn2" aria-label="Zoom out" onClick={() => setZoom((z) => Math.max(0.3, Number((z - 0.1).toFixed(2))))}>
          −
        </button>
        <button
          type="button"
          className="j-btn2"
          onClick={() => {
            const width = box.current?.clientWidth ?? 0
            const height = box.current?.clientHeight ?? 0
            const fit = width && height ? Math.min((width - 24) / layout.canvas.w, (height - 24) / layout.canvas.h, 1) : 1
            setZoom(Number(Math.max(0.25, fit).toFixed(2)))
            setPan({ x: 0, y: 0 })
          }}
        >
          Fit
        </button>
        <span className="j-muted">{Math.round(zoom * 100)}% · drag to move</span>
      </div>
      <div
        ref={box}
        className="j-cgraph-view"
        onPointerDown={(event) => {
          drag.current = { x: event.clientX, y: event.clientY, px: pan.x, py: pan.y }
          event.currentTarget.setPointerCapture(event.pointerId)
        }}
        onPointerMove={(event) => {
          if (!drag.current) return
          setPan({
            x: drag.current.px + (event.clientX - drag.current.x),
            y: drag.current.py + (event.clientY - drag.current.y),
          })
        }}
        onPointerUp={() => {
          drag.current = null
        }}
      >
        <div
          className="j-cgraph-stage"
          style={{
            width: layout.canvas.w,
            height: layout.canvas.h,
            transform: `translate(${pan.x}px, ${pan.y}px) scale(${zoom})`,
          }}
        >
          <svg className="j-cgraph-lines" width={layout.canvas.w} height={layout.canvas.h} aria-hidden="true">
            {layout.links.map((link) => {
              const status = statusOf(link.to).status
              return (
                <line
                  key={`${link.from}-${link.to}`}
                  x1={link.x1}
                  y1={link.y1}
                  x2={link.x2}
                  y2={link.y2}
                  stroke={LINE[status]}
                  strokeWidth={3}
                  strokeDasharray={status === 'unknown' ? '8 7' : undefined}
                  strokeLinecap="round"
                  opacity={0.85}
                />
              )
            })}
          </svg>
          {nodes.map((node) => {
            const at = layout.positions.get(node.key)
            if (!at) return null
            const status = statusOf(node.key)
            return (
              <article
                key={node.key}
                className={`j-cgraph-node j-cgraph-${status.status}`}
                style={{ left: at.x, top: at.y }}
              >
                <ItemName title={node.item?.title ?? node.target} type={node.item?.item_type} />
                <span className={`j-cgraph-word j-cgraph-word-${status.status}`}>{status.word}</span>
              </article>
            )
          })}
        </div>
      </div>
      <div className="j-cgraph-legend">
        <span><i className="j-dot j-dot-seen" /> Line green: this person can see it</span>
        <span><i className="j-dot j-dot-not" /> Line red: this person cannot</span>
        <span><i className="j-dot j-dot-unknown" /> Dashed: cannot tell, the card says why</span>
        {report.nodes.length > nodes.length ? (
          <span className="j-muted">Showing the first {nodes.length} of {report.nodes.length}.</span>
        ) : null}
      </div>
    </div>
  )
}

function buildLayout(nodes: DependencyReport['nodes'], edges: DependencyReport['edges']) {
  const root = nodes.find((node) => node.depth === 0) ?? nodes[0]
  const first = nodes.filter((node) => node.depth === 1)
  const deeper = nodes.filter((node) => node.depth > 1)
  const parentOf = new Map<string, string>()
  for (const edge of edges) parentOf.set(edge.target, edge.source)

  const ring = (count: number) => Math.max(250, (count * (CARD_W + 30)) / (2 * Math.PI))
  const r1 = first.length ? ring(first.length) : 0
  const r2 = first.length ? r1 + ring(Math.max(deeper.length, 1)) + 110 : ring(Math.max(deeper.length, 1))
  const canvas = {
    w: Math.round(2 * (r2 + CARD_W)),
    h: Math.round(2 * (r2 + CARD_H)),
  }
  const centre = { x: canvas.w / 2, y: canvas.h / 2 }
  const positions = new Map<string, Placed>()
  if (!root) return { positions, links: [], canvas }

  positions.set(root.key, { key: root.key, ...centre })

  const angleOf = new Map<string, number>()
  first.forEach((node, index) => {
    const angle = -Math.PI / 2 + (index * 2 * Math.PI) / Math.max(first.length, 1)
    angleOf.set(node.key, angle)
    positions.set(node.key, {
      key: node.key,
      x: centre.x + r1 * Math.cos(angle),
      y: centre.y + r1 * Math.sin(angle),
    })
  })

  // Deeper links stay in their parent's slice, so a line never crosses the circle.
  const sector = first.length ? (2 * Math.PI) / first.length : 2 * Math.PI
  const byParent = new Map<string, typeof deeper>()
  const orphans: typeof deeper = []
  for (const node of deeper) {
    const parent = parentOf.get(node.key)
    if (parent && angleOf.has(parent)) byParent.set(parent, [...(byParent.get(parent) ?? []), node])
    else orphans.push(node)
  }
  for (const [parent, children] of byParent) {
    const base = angleOf.get(parent) as number
    children.forEach((node, index) => {
      const spread = sector * 0.8
      const angle = children.length === 1
        ? base
        : base - spread / 2 + (index * spread) / (children.length - 1)
      positions.set(node.key, {
        key: node.key,
        x: centre.x + r2 * Math.cos(angle),
        y: centre.y + r2 * Math.sin(angle),
      })
    })
  }
  orphans.forEach((node, index) => {
    const angle = -Math.PI / 2 + (index * 2 * Math.PI) / Math.max(orphans.length, 1)
    positions.set(node.key, {
      key: node.key,
      x: centre.x + r2 * Math.cos(angle),
      y: centre.y + r2 * Math.sin(angle),
    })
  })

  const links = edges
    .map((edge) => {
      const from = positions.get(edge.source)
      const to = positions.get(edge.target)
      if (!from || !to) return null
      return { from: edge.source, to: edge.target, x1: from.x, y1: from.y, x2: to.x, y2: to.y }
    })
    .filter((link): link is NonNullable<typeof link> => link !== null)

  return { positions, links, canvas }
}
