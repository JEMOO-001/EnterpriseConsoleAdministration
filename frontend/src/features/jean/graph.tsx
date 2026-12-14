import { useMemo, useState } from 'react'
import type { DependencyReport } from '../../api/content-types'
import { TypeBadge } from '../easy/easy-kit'
import type { Explained } from './access-status'
import { readableName } from './readable-name'

export type Finding = 'sharing_allows' | 'sharing_blocks' | 'unknown'

const W = 236
const H = 80
const CHIP_H = 34
const GAP_X = 70
const GAP_Y = 12
const BRANCH_GAP = 16
const LINE = { seen: '#1f7a44', not_seen: '#c62828', unknown: '#b08968' } as const
const RANK = { seen: 0, unknown: 1, not_seen: 2 } as const
const UNKNOWN_KEY = 'group:unknown'

type Node = DependencyReport['nodes'][number]

interface Shown {
  key: string
  kind: 'card' | 'chip' | 'unknown'
  x: number
  y: number
  h: number
  node?: Node
  st?: Explained
  detail?: string | null
  inside: number
  label?: string
}

const fallback: Explained = {
  status: 'unknown',
  word: 'Cannot tell',
  reason: 'The Console did not report this link.',
  short: 'not checked',
}

function serviceBase(url: string | null | undefined, kind: 'featureserver' | 'mapserver') {
  if (!url) return null
  const clean = url
    .trim()
    .toLowerCase()
    .replace(/\?.*$/, '')
    .replace(/\/+$/, '')
    .replace(/\/\d+$/, '')
  return clean.endsWith(`/${kind}`) ? clean.slice(0, -kind.length - 1) : null
}

/** Last readable service name in an item's URL, used to tell two items with the same title apart. */
function serviceName(url: string | null | undefined) {
  if (!url) return null
  const parts = url.split('?')[0].split('/').filter(Boolean)
  const at = parts.findIndex((part) => /^(feature|map|image|vectortile|scene)server$/i.test(part))
  if (at > 0) return decodeURIComponent(parts[at - 1]).replace(/_/g, ' ')
  return null
}

/**
 * Compact left-to-right tree built to be read, not to show everything at once. The item is on the
 * left; what it uses sits to the right with the red ones first. Branches below the first level start
 * closed, long lists end in a "+N more" chip, a Feature Service and its map image layer are one card,
 * and everything the Console could not settle is one grouped card instead of a tangle of dashed
 * lines. The line and the card edge carry the answer: green can see, red cannot (click to share).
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
  const [open, setOpen] = useState<Set<string>>(new Set())
  const [all, setAll] = useState<Set<string>>(new Set())
  const [unknownOpen, setUnknownOpen] = useState(false)
  const toggle = (set: Set<string>, key: string, put: (next: Set<string>) => void) => {
    const next = new Set(set)
    if (next.has(key)) next.delete(key)
    else next.add(key)
    put(next)
  }

  const model = useMemo(() => buildModel(report, statuses), [report, statuses])
  const layout = useMemo(() => place(model, open, all), [model, open, all])
  const rootNode = model.root

  return (
    <div className="j-cgraph">
      <div className="j-cgraph-heads" aria-hidden="true">
        <span>◀ Uses this item (not read here)</span>
        <span>This item uses ▶</span>
      </div>
      <div className="j-cgraph-view">
        <div className="j-cgraph-stage" style={{ width: layout.w, height: layout.h }}>
          <svg className="j-cgraph-lines" width={layout.w} height={layout.h} aria-hidden="true">
            {layout.links.map((link) => {
              const mid = (link.x1 + link.x2) / 2
              return (
                <path
                  key={`${link.from}-${link.to}`}
                  d={`M${link.x1},${link.y1} C${mid},${link.y1} ${mid},${link.y2} ${link.x2},${link.y2}`}
                  fill="none"
                  stroke={LINE[link.status]}
                  strokeWidth={2.5}
                  strokeDasharray={link.status === 'unknown' ? '7 6' : undefined}
                  strokeLinecap="round"
                  opacity={0.85}
                />
              )
            })}
          </svg>
          {layout.shown.map((shown) => {
            const style = { left: shown.x, top: shown.y, height: shown.h }
            if (shown.kind === 'chip') {
              return (
                <button
                  key={shown.key}
                  type="button"
                  className="j-cgraph-chip"
                  style={style}
                  onClick={() => toggle(all, shown.label ?? '', setAll)}
                >
                  + {shown.inside} more
                </button>
              )
            }
            if (shown.kind === 'unknown') {
              return (
                <button
                  key={shown.key}
                  type="button"
                  className="j-cgraph-node j-cgraph-unknown j-cgraph-click-soft"
                  style={style}
                  aria-expanded={unknownOpen}
                  onClick={() => setUnknownOpen(!unknownOpen)}
                >
                  <span className="j-cgraph-name">
                    <b>Cannot tell ({shown.inside})</b>
                  </span>
                  <span className="j-cgraph-sub">
                    Portal did not give enough to decide. {unknownOpen ? 'Hide ▾' : 'Show ▸'}
                  </span>
                </button>
              )
            }
            const node = shown.node as Node
            const st = shown.st as Explained
            const isRoot = node.key === rootNode?.key
            const red = !isRoot && st.status === 'not_seen' && Boolean(onShare)
            const readable = readableName(node.item?.title ?? node.target, node.item?.item_type)
            const kids = shown.inside
            return (
              <article
                key={shown.key}
                className={`j-cgraph-node j-cgraph-${isRoot ? 'root' : st.status}${red ? ' j-cgraph-click' : ''}`}
                style={style}
                title={st.reason}
                role={red ? 'button' : undefined}
                tabIndex={red ? 0 : undefined}
                onClick={red ? () => onShare?.(node.key) : undefined}
                onKeyDown={
                  red
                    ? (event) => {
                        if (event.key === 'Enter') onShare?.(node.key)
                      }
                    : undefined
                }
              >
                <span className="j-cgraph-name">
                  <bdi>{readable.name}</bdi>
                </span>
                <span className="j-cgraph-sub">
                  {readable.badgeType ? <TypeBadge type={readable.badgeType} /> : null}
                  {shown.detail ? <span className="j-cgraph-detail">{shown.detail}</span> : null}
                  {kids > 0 && !isRoot ? (
                    <button
                      type="button"
                      className="j-cgraph-fold"
                      aria-expanded={open.has(node.key)}
                      onClick={(event) => {
                        event.stopPropagation()
                        toggle(open, node.key, setOpen)
                      }}
                    >
                      {open.has(node.key) ? '▾ hide' : `▸ ${kids} inside`}
                    </button>
                  ) : null}
                  <span className={`j-cgraph-word j-cgraph-word-${st.status}`}>
                    {isRoot ? 'This item' : red ? 'Share…' : st.word}
                  </span>
                </span>
              </article>
            )
          })}
        </div>
      </div>
      {unknownOpen && model.unknown.length > 0 ? (
        <div className="j-cgraph-unknown-list">
          <b>Cannot tell ({model.unknown.length})</b>
          {model.unknown.map((entry) => {
            const readable = readableName(
              entry.node.item?.title ?? entry.node.target,
              entry.node.item?.item_type,
            )
            return (
              <div className="j-row" key={entry.node.key}>
                <div className="grow">
                  <bdi>
                    <b>{readable.name}</b>
                  </bdi>{' '}
                  {readable.badgeType ? <TypeBadge type={readable.badgeType} /> : null}{' '}
                  {entry.detail ? <span className="j-muted">{entry.detail}</span> : null}
                  <p className="j-reason">{entry.st.reason}</p>
                </div>
              </div>
            )
          })}
        </div>
      ) : null}
      <div className="j-cgraph-legend">
        <span>
          <i className="j-dot j-dot-seen" /> green: can see
        </span>
        <span>
          <i className="j-dot j-dot-not" /> red: cannot see (click to fix)
        </span>
        <span>
          <i className="j-dot j-dot-unknown" /> brown: cannot tell (one grouped card)
        </span>
        {report.truncated ? (
          <span className="j-muted">The Console stopped reading at its limit.</span>
        ) : null}
      </div>
    </div>
  )
}

interface Entry {
  node: Node
  st: Explained
  detail: string | null
}

function buildModel(report: DependencyReport, statuses: Record<string, Explained>) {
  const nodes = report.nodes
  const byKey = new Map(nodes.map((node) => [node.key, node]))
  const root = nodes.find((node) => node.depth === 0) ?? nodes[0]
  const stOf = (key: string) => statuses[key] ?? fallback

  // A Feature Service and its map image layer are one card; the worse answer wins.
  const absorbed = new Map<string, string>()
  const features = new Map<string, string>()
  for (const node of nodes) {
    if (node.item?.item_type === 'Feature Service') {
      const base = serviceBase(node.item.url, 'featureserver')
      if (base && !features.has(base)) features.set(base, node.key)
    }
  }
  const mergedSt = new Map<string, Explained>()
  const paired = new Set<string>()
  for (const node of nodes) {
    if (node.item?.item_type !== 'Map Service') continue
    const base = serviceBase(node.item.url, 'mapserver')
    const feature = base ? features.get(base) : undefined
    if (!feature) continue
    absorbed.set(node.key, feature)
    paired.add(feature)
    const a = mergedSt.get(feature) ?? stOf(feature)
    const b = stOf(node.key)
    mergedSt.set(feature, RANK[b.status] > RANK[a.status] ? b : a)
  }
  const status = (key: string) => mergedSt.get(key) ?? stOf(key)
  const resolve = (key: string) => absorbed.get(key) ?? key

  const parentOf = new Map<string, string>()
  for (const edge of report.edges) {
    const target = resolve(edge.target)
    const source = resolve(edge.source)
    if (
      target === source ||
      target === root?.key ||
      parentOf.has(target) ||
      absorbed.has(edge.target)
    )
      continue
    parentOf.set(target, source)
  }

  // Duplicate readable names get a second line so two "administrative boundaries" can be told apart.
  const nameCount = new Map<string, number>()
  for (const node of nodes) {
    if (absorbed.has(node.key)) continue
    const name = readableName(node.item?.title ?? node.target, node.item?.item_type).name
    nameCount.set(name, (nameCount.get(name) ?? 0) + 1)
  }
  const detailOf = (node: Node): string | null => {
    const readable = readableName(node.item?.title ?? node.target, node.item?.item_type)
    const bits: string[] = []
    if (readable.detail) bits.push(readable.detail)
    else if ((nameCount.get(readable.name) ?? 0) > 1) {
      const service = serviceName(node.item?.url)
      bits.push(
        service && service !== readable.name
          ? service
          : node.item?.owner
            ? `by ${node.item.owner}`
            : `id ${node.key.slice(0, 6)}`,
      )
    }
    if (paired.has(node.key)) bits.push('+ map layer')
    return bits.length ? bits.join(' · ') : null
  }

  const unknown: Entry[] = []
  const isUnknown = (key: string) => key !== root?.key && status(key).status === 'unknown'
  const kids = new Map<string, Entry[]>()
  for (const node of nodes) {
    if (!root || node.key === root.key || absorbed.has(node.key)) continue
    const st = status(node.key)
    const entry = { node, st, detail: detailOf(node) }
    if (isUnknown(node.key)) {
      unknown.push(entry)
      continue
    }
    // Climb past anything grouped as "cannot tell" so a known child still hangs from a known parent.
    let parent = parentOf.get(node.key) ?? root.key
    let guard = 0
    while (parent !== root.key && isUnknown(parent) && guard++ < 50)
      parent = parentOf.get(parent) ?? root.key
    kids.set(parent, [...(kids.get(parent) ?? []), entry])
  }
  for (const list of kids.values()) list.sort((a, b) => RANK[b.st.status] - RANK[a.st.status])
  void byKey
  return {
    root,
    kids,
    unknown,
    rootEntry: root ? { node: root, st: status(root.key), detail: null } : null,
  }
}

function place(model: ReturnType<typeof buildModel>, open: Set<string>, all: Set<string>) {
  const shown: Shown[] = []
  const links: {
    from: string
    to: string
    x1: number
    y1: number
    x2: number
    y2: number
    status: keyof typeof LINE
  }[] = []
  const root = model.rootEntry
  if (!root) return { shown, links, w: W, h: H }
  let cursor = 0
  let maxDepth = 0
  const cap = (depth: number) => (depth === 1 ? 8 : 5)

  const put = (item: Omit<Shown, 'x' | 'y' | 'h'> & { h: number }, depth: number, y: number) => {
    maxDepth = Math.max(maxDepth, depth)
    shown.push({ ...item, x: depth * (W + GAP_X), y })
    return y + item.h / 2
  }
  const link = (from: Shown | undefined, to: Shown, status: keyof typeof LINE) => {
    if (!from) return
    links.push({
      from: from.key,
      to: to.key,
      x1: from.x + W,
      y1: from.y + from.h / 2,
      x2: to.x,
      y2: to.y + to.h / 2,
      status,
    })
  }

  const walk = (entry: Entry, depth: number): number => {
    const list = model.kids.get(entry.node.key) ?? []
    const expanded = depth === 0 || open.has(entry.node.key)
    const showAll = all.has(entry.node.key)
    const visible = expanded ? (showAll ? list : list.slice(0, cap(depth + 1))) : []
    const hidden = expanded ? list.length - visible.length : 0
    const extraUnknown = depth === 0 && model.unknown.length > 0
    const childYs: { y: number; make: () => void }[] = []
    const before = shown.length
    const start = cursor
    const ys: number[] = []
    const added: Shown[] = []
    visible.forEach((child) => {
      const cy = walk(child, depth + 1)
      ys.push(cy)
      added.push(shown.find((s) => s.key === child.node.key) as Shown)
    })
    if (hidden > 0) {
      const y = cursor
      cursor += CHIP_H + GAP_Y
      ys.push(
        put(
          {
            key: `chip:${entry.node.key}`,
            kind: 'chip',
            inside: hidden,
            label: entry.node.key,
            h: CHIP_H,
          },
          depth + 1,
          y,
        ),
      )
    }
    if (extraUnknown) {
      const y = cursor
      cursor += H + GAP_Y
      ys.push(
        put(
          { key: UNKNOWN_KEY, kind: 'unknown', inside: model.unknown.length, h: H },
          depth + 1,
          y,
        ),
      )
    }
    void childYs
    void before
    let y: number
    if (ys.length === 0) {
      y = cursor
      cursor += H + GAP_Y
    } else {
      y = (ys[0] + ys[ys.length - 1]) / 2 - H / 2
      if (depth > 0) cursor += BRANCH_GAP
    }
    void start
    const me: Shown = {
      key: entry.node.key,
      kind: 'card',
      node: entry.node,
      st: entry.st,
      detail: entry.detail,
      inside: list.length,
      x: 0,
      y: 0,
      h: H,
    }
    const at = put(me, depth, y)
    const mine = shown[shown.length - 1]
    for (const child of added) link(mine, child, (child.st as Explained).status)
    for (const s of shown) {
      if (s.kind === 'unknown' && s.key === UNKNOWN_KEY && depth === 0) link(mine, s, 'unknown')
    }
    return at
  }
  walk(root, 0)
  const w = (maxDepth + 1) * W + maxDepth * GAP_X
  const h = Math.max(H, cursor - GAP_Y)
  return { shown, links, w, h }
}
