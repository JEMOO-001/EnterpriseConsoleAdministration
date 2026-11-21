import type { DependencyReport, PortalItem } from '../../../api/content-types'
import type { UserAccessTrace, UserTraceAccess } from '../../../api/user-trace'

/**
 * Pure model for the item-details dependency graph. No React, no DOM: given
 * a dependency report or a user trace it returns positioned nodes and edge
 * paths, so the SVG component only renders what this module computed.
 *
 * Two views, one model each:
 * - Structure: how the items connect (app → map → services). Edges are
 *   structural and always green; a node can still be broken (its service
 *   does not respond), but the edge never cuts — the webmap always sees its
 *   services. The break lives in the reach view.
 * - Reach: what one user can reach. Edges run user → each item; an edge to
 *   an item the user cannot reach cuts halfway (solid to the cut, faint
 *   dashed remainder) with a pulsing ✕ at the cut point.
 */

export interface Point {
  x: number
  y: number
}

export type GraphNodeStatus = 'ok' | 'broken' | 'unknown'
export type GraphEdgeState = 'flowing' | 'cut' | 'unknown'

export interface PlacedNode {
  key: string
  title: string
  /** Short human-readable name shown on the node; the full title is the tooltip. */
  shortTitle: string
  /** Portal type name, or null when the Console does not know it. */
  type: string | null
  status: GraphNodeStatus
  /** Item id when the node is a Portal item; null for URL-only references. */
  itemId: string | null
  /** Item-page link when the node is an item; null otherwise. */
  to: string | null
  /** True when a URL-only node adopted the status of the Portal item
      whose service URL it is (see normaliseServiceUrl). */
  resolvedFromUrl?: boolean
  /** True for the reach view's user node (the subject, not an item). */
  subject?: boolean
  x: number
  y: number
  width: number
  height: number
}

export interface GraphEdge {
  id: string
  /** Full edge path, or the solid part up to the cut when cut. */
  d: string
  /** Faint remainder past the cut; null when the edge does not cut. */
  remainderD: string | null
  /** Point where the edge cuts; null when it does not cut. */
  cut: Point | null
  /** Small label drawn on the edge (structure view: "contains"). */
  label: string | null
  labelPoint: Point | null
  state: GraphEdgeState
}

export interface StructureGraph {
  nodes: PlacedNode[]
  edges: GraphEdge[]
  width: number
  height: number
  /** Nodes the layout dropped (column cap); 0 means the graph is complete. */
  truncated: number
  /** URL nodes that adopted the status of their matching Portal item. */
  resolvedUrlCount: number
  /** URL nodes with no matching Portal item that the probe could not
      check; their status stays Not checked. A probed address is not
      counted here, whether it answered (Responding) or not (Blocked). */
  unresolvedUrlCount: number
}

export interface ReachGraph {
  username: string
  /** Groups the user belongs to, when the trace reported it. */
  groupCount: number | null
  nodes: PlacedNode[]
  edges: GraphEdge[]
  width: number
  height: number
  /** True when at least one edge cuts. */
  blocked: boolean
  incomplete: boolean
  /** True when the user is a Portal Administrator: every row is shown
      as reachable regardless of sharing, and blocked is false. */
  adminOverride: boolean
  /** URL steps that adopted the access of their matching Portal item. */
  resolvedUrlCount: number
  /** URL steps with no matching Portal item whose access stays Not
      checked. A probed address is not counted here, whether it answered
      (Responding) or not (Blocked). */
  unresolvedUrlCount: number
}

export const GRAPH_NODE_WIDTH = 300
/** Structure columns are wider than the reach subject node, so their
 * 3-part titles fit; reach edges must still start at x=300, as the
 * existing reach test requires. */
export const GRAPH_STRUCTURE_NODE_WIDTH = 300
/** Structure nodes carry a 3-part short title, so they need room to wrap
 * onto up to three lines without clipping. The node is a column now —
 * title on its own row, badge and status on a second row — so the title
 * gets the full node width instead of the ~100px left after the status
 * and ✓ shared its row, which broke words mid-word ("Permis sion",
 * "Catego ry") and clipped the badge at the bottom edge. At the 13px
 * title cap the worst case (three title lines + badge + status row) is
 * ~91px; 136px leaves headroom for the canvas scale at side-by-side
 * widths, with the slack centred. Reach rows are one title line, so
 * they stay compact at 72px. */
export const GRAPH_NODE_HEIGHT = 72
export const GRAPH_STRUCTURE_NODE_HEIGHT = 136
/** The reach subject is the fan-out source: taller than a row so its
 * edge starts spread out instead of bundling on one point. */
export const GRAPH_SUBJECT_NODE_HEIGHT = 96
const GRAPH_COLUMN_GAP = 56
const GRAPH_ROW_GAP = 20
const GRAPH_COLUMN_NODE_CAP = 6
const GRAPH_MAX_DEPTH = 3
const REACH_COLUMN_X = 350
const REACH_NODE_WIDTH = 520
const CUT_T = 0.55

/** Point on a cubic Bézier at parameter t. */
export function cubicPoint(p0: Point, p1: Point, p2: Point, p3: Point, t: number): Point {
  const u = 1 - t
  return {
    x: u ** 3 * p0.x + 3 * u * u * t * p1.x + 3 * u * t * t * p2.x + t ** 3 * p3.x,
    y: u ** 3 * p0.y + 3 * u * u * t * p1.y + 3 * u * t * t * p2.y + t ** 3 * p3.y,
  }
}

type Cubic = readonly [Point, Point, Point, Point]

/** Split a cubic at t (de Casteljau) into its two sub-curves. */
export function splitCubic(
  p0: Point,
  p1: Point,
  p2: Point,
  p3: Point,
  t: number,
): {
  left: Cubic
  right: Cubic
} {
  const lerp = (a: Point, b: Point): Point => ({
    x: a.x + (b.x - a.x) * t,
    y: a.y + (b.y - a.y) * t,
  })
  const q0 = lerp(p0, p1)
  const q1 = lerp(p1, p2)
  const q2 = lerp(p2, p3)
  const r0 = lerp(q0, q1)
  const r1 = lerp(q1, q2)
  const mid = lerp(r0, r1)
  return {
    left: [p0, q0, r0, mid],
    right: [mid, r1, q2, p3],
  }
}

function cubicPath(points: Cubic): string {
  const [p0, p1, p2, p3] = points
  return `M ${round(p0.x)} ${round(p0.y)} C ${round(p1.x)} ${round(p1.y)}, ${round(p2.x)} ${round(p2.y)}, ${round(p3.x)} ${round(p3.y)}`
}

function round(value: number): number {
  return Math.round(value * 10) / 10
}

function statusOf(state: 'observed' | 'unavailable' | 'unverified'): GraphNodeStatus {
  if (state === 'observed') return 'ok'
  if (state === 'unavailable') return 'broken'
  return 'unknown'
}

/**
 * One status vocabulary everywhere the graph, its tables and the
 * investigation list report a result: Responding / Blocked / Not checked.
 * Colour and symbol always accompany the word, never replace it.
 * "Not checked" is not a verdict: it means the Console never contacted
 * the thing — it is neither OK nor an issue. "Unknown" said the same
 * thing but read like a third verdict, which is what the maintainer asked about:
 * if it responds we say Responding, if it does not we say Blocked, and
 * if we never checked we say so plainly.
 */
export function graphStatusLabel(
  status: GraphNodeStatus,
): 'Responding' | 'Blocked' | 'Not checked' {
  if (status === 'ok') return 'Responding'
  if (status === 'broken') return 'Blocked'
  return 'Not checked'
}

/**
 * Short name for a graph node. Item titles pass through unchanged. A raw
 * service URL becomes "service / ServerType / layer N" — e.g.
 * "https://…/بحيرة_المنزلة/FeatureServer/5" becomes
 * "بحيرة المنزلة / FeatureServer / layer 5" — so nodes that share a
 * service are distinguishable without reading a truncated URL. The full
 * URL stays available as the node's tooltip and in the table.
 */
export function shortNodeTitle(title: string): string {
  if (!/^https?:\/\//i.test(title)) return title
  try {
    const url = new URL(title)
    const parts = decodeURIComponent(url.pathname)
      .split('/')
      .filter((part) => part.length > 0)
    const serverIndex = parts.findIndex((part) =>
      /(Feature|Map|Image|VectorTile|Scene|GeoData|Globe)Server/i.test(part),
    )
    if (serverIndex >= 0) {
      const service = (parts[serverIndex - 1] ?? url.hostname).replace(/_/g, ' ')
      const server = parts[serverIndex]
      const layer = parts[serverIndex + 1]
      const layerText = layer && /^\d+$/.test(layer) ? ` / layer ${layer}` : ''
      return `${service} / ${server}${layerText}`
    }
    const tail = parts.slice(-2).join(' / ').replace(/_/g, ' ')
    return tail ? `${url.hostname} / ${tail}` : url.hostname
  } catch {
    return title
  }
}

/**
 * Normalise a service URL so the same service compares equal however it
 * was written: percent-encoded Arabic
 * (".../services/%D8%A8%D8%AD%D9%8A%D8%B1%D8%A9_%D8%A7%D9%84%D9%85%D9%86%D8%B2%D9%84%D8%A9/FeatureServer")
 * and the same URL in Arabic (".../services/بحيرة_المنزلة/FeatureServer")
 * are one service, as are a URL with a trailing slash or a differently
 * cased host. The path itself keeps its case: ArcGIS service names are
 * case-sensitive. Query strings and fragments are not part of the service.
 */
export function normaliseServiceUrl(value: string): string {
  let decoded = value.trim()
  for (let pass = 0; pass < 2; pass += 1) {
    try {
      const next = decodeURIComponent(decoded)
      if (next === decoded) break
      decoded = next
    } catch {
      break
    }
  }
  decoded = decoded.split('?')[0].split('#')[0]
  while (decoded.endsWith('/')) decoded = decoded.slice(0, -1)
  try {
    const url = new URL(decoded)
    return `${url.protocol}//${url.hostname.toLowerCase()}${url.port ? `:${url.port}` : ''}${url.pathname}`
  } catch {
    return decoded.toLowerCase()
  }
}

/**
 * The service a URL belongs to: the URL with a trailing layer number
 * ("/FeatureServer/5") stripped, so a layer reference resolves to the
 * service item that governs its sharing. A bare service URL is unchanged.
 */
export function serviceUrlBase(value: string): string {
  const normalised = normaliseServiceUrl(value)
  return normalised.replace(/\/\d+$/, '')
}

/**
 * Map every service URL the dependency report knows to the Portal item
 * that serves it: a normalised item URL (and its layer-less base) maps to
 * that item's key. The same service can appear twice in a report — once
 * as a Portal item (observed, Responding) and once as a bare service URL
 * the backend never contacted (unverified, Not checked) — and this map is
 * what lets the graph treat them as one service.
 */
export function buildUrlToItemId(report: DependencyReport): Map<string, string> {
  const byUrl = new Map<string, string>()
  const add = (url: string | null, key: string) => {
    if (!url) return
    const exact = normaliseServiceUrl(url)
    if (!byUrl.has(exact)) byUrl.set(exact, key)
    const base = serviceUrlBase(url)
    if (!byUrl.has(base)) byUrl.set(base, key)
  }
  for (const node of report.nodes) {
    if (node.kind === 'item' && node.item?.url) add(node.item.url, node.key)
  }
  return byUrl
}

/** Start point of an edge on its source node's right edge, spread over the node's height. */
function spreadStart(node: PlacedNode, index: number, count: number): Point {
  if (count <= 1) return { x: node.x + node.width, y: node.y + node.height / 2 }
  const top = node.y + 10
  const bottom = node.y + node.height - 10
  return { x: node.x + node.width, y: top + ((bottom - top) * index) / (count - 1) }
}

/** Horizontal connector between two node centres, curved like the mockup. */
function connector(from: Point, to: Point): Cubic {
  const midX = (from.x + to.x) / 2
  return [from, { x: midX, y: from.y }, { x: midX, y: to.y }, to]
}

function buildEdge(
  id: string,
  from: Point,
  to: Point,
  state: GraphEdgeState,
  label: string | null,
): GraphEdge {
  const curve = connector(from, to)
  if (state !== 'cut') {
    return {
      id,
      d: cubicPath(curve),
      remainderD: null,
      cut: null,
      label,
      labelPoint: label ? cubicPoint(...curve, 0.5) : null,
      state,
    }
  }
  const { left, right } = splitCubic(...curve, CUT_T)
  return {
    id,
    d: cubicPath(left),
    remainderD: cubicPath(right),
    cut: cubicPoint(...curve, CUT_T),
    label,
    labelPoint: null,
    state,
  }
}

/**
 * Structure graph: the root item plus its dependencies, grouped in columns
 * by depth. Columns past the cap keep their first rows and count the rest
 * as truncated, so the graph never grows past the page.
 */
export function buildStructureGraph(report: DependencyReport, root: PortalItem): StructureGraph {
  const columns = new Map<number, PlacedNode[]>()
  const rootNode: PlacedNode = {
    key: report.root_id,
    title: root.title,
    shortTitle: root.title,
    type: root.item_type,
    status: 'ok',
    itemId: root.id,
    to: `/items/${root.id}`,
    x: 0,
    y: 0,
    width: GRAPH_STRUCTURE_NODE_WIDTH,
    height: GRAPH_STRUCTURE_NODE_HEIGHT,
  }
  columns.set(0, [rootNode])
  let truncated = 0
  const byKey = new Map<string, PlacedNode>([[rootNode.key, rootNode]])
  // Deterministic column order: Portal items first, then URL-only references,
  // each alphabetical by display title.
  const ordered = [...report.nodes].sort((a, b) => {
    const kindRank = (kind: string) => (kind === 'item' ? 0 : 1)
    return (
      kindRank(a.kind) - kindRank(b.kind) ||
      (a.item?.title ?? a.target).localeCompare(b.item?.title ?? b.target)
    )
  })
  for (const node of ordered) {
    if (node.key === report.root_id || node.depth < 1) continue
    if (node.depth > GRAPH_MAX_DEPTH) {
      truncated += 1
      continue
    }
    const column = columns.get(node.depth) ?? []
    if (column.length >= GRAPH_COLUMN_NODE_CAP) {
      truncated += 1
      continue
    }
    const placed: PlacedNode = {
      key: node.key,
      title: node.item?.title ?? node.target,
      shortTitle: node.item?.title ?? shortNodeTitle(node.target),
      type: node.item?.item_type ?? null,
      status: statusOf(node.state),
      itemId: node.kind === 'item' ? node.key : null,
      to: node.kind === 'item' ? `/items/${node.key}` : null,
      x: 0,
      y: 0,
      width: GRAPH_STRUCTURE_NODE_WIDTH,
      height: GRAPH_STRUCTURE_NODE_HEIGHT,
    }
    column.push(placed)
    columns.set(node.depth, column)
    byKey.set(node.key, placed)
  }
  const depths = [...columns.keys()].sort((a, b) => a - b)
  const maxRows = Math.max(...[...columns.values()].map((column) => column.length))
  for (const depth of depths) {
    const column = columns.get(depth) ?? []
    column.forEach((node, row) => {
      node.x = depth * (GRAPH_STRUCTURE_NODE_WIDTH + GRAPH_COLUMN_GAP)
      node.y = row * (GRAPH_STRUCTURE_NODE_HEIGHT + GRAPH_ROW_GAP)
    })
  }
  const width = depths.length * GRAPH_STRUCTURE_NODE_WIDTH + (depths.length - 1) * GRAPH_COLUMN_GAP
  const height = maxRows * GRAPH_STRUCTURE_NODE_HEIGHT + (maxRows - 1) * GRAPH_ROW_GAP
  const edges: GraphEdge[] = []
  // Edges sharing a source spread their start points over that node's
  // right edge instead of converging on its centre, so each edge can be
  // traced to its target. The label stays "contains" in the model; the
  // component renders that label once per graph, not once per edge.
  // Start order follows target order (top target first): assigning
  // ordinals in report order let curves cross when the report listed a
  // lower target before a higher one.
  const edgesBySource = new Map<string, number>()
  const edgeOrdinal = new Map<number, number>()
  const edgesBySourceList = new Map<string, number[]>()
  report.edges.forEach((edge, index) => {
    if (byKey.has(edge.source) && byKey.has(edge.target)) {
      const list = edgesBySourceList.get(edge.source) ?? []
      list.push(index)
      edgesBySourceList.set(edge.source, list)
    }
  })
  for (const [source, list] of edgesBySourceList) {
    edgesBySource.set(source, list.length)
    list
      .sort(
        (a, b) =>
          (byKey.get(report.edges[a].target)?.y ?? 0) - (byKey.get(report.edges[b].target)?.y ?? 0),
      )
      .forEach((edgeIndex, ordinal) => edgeOrdinal.set(edgeIndex, ordinal))
  }
  report.edges.forEach((edge, index) => {
    const source = byKey.get(edge.source)
    const target = byKey.get(edge.target)
    if (!source || !target) return
    const ordinal = edgeOrdinal.get(index) ?? 0
    edges.push(
      buildEdge(
        `struct-edge-${index}`,
        spreadStart(source, ordinal, edgesBySource.get(edge.source) ?? 1),
        { x: target.x, y: target.y + target.height / 2 },
        'flowing',
        'contains',
      ),
    )
  })
  // A URL node is the same service as a Portal item node when their
  // service URLs match after normalisation — a URL the probe could not
  // check stays "unverified" (Not checked) even when the same service is
  // right there in the report as an observed item (Responding). Adopt the
  // node instead of showing one service twice with two different
  // verdicts. A URL with no matching item that the probe could not check
  // stays Not checked and is counted, so the page can say why instead of
  // showing a bare Not checked. A probed URL already carries its own
  // verdict (Responding when it answered, Blocked when it did not), so
  // it is not counted as unresolved.
  const urlToItem = buildUrlToItemId(report)
  if (root.url) {
    const exact = normaliseServiceUrl(root.url)
    if (!urlToItem.has(exact)) urlToItem.set(exact, root.id)
    const base = serviceUrlBase(root.url)
    if (!urlToItem.has(base)) urlToItem.set(base, root.id)
  }
  let resolvedUrlCount = 0
  let unresolvedUrlCount = 0
  for (const node of report.nodes) {
    if (node.kind !== 'url') continue
    const placed = byKey.get(node.key)
    if (!placed) continue
    const itemKey =
      urlToItem.get(normaliseServiceUrl(node.target)) ?? urlToItem.get(serviceUrlBase(node.target))
    const matched = itemKey ? byKey.get(itemKey) : undefined
    if (matched && matched.status !== 'unknown') {
      placed.status = matched.status
      placed.itemId = matched.itemId ?? matched.key
      placed.to = `/items/${matched.key}`
      placed.type = matched.type
      placed.resolvedFromUrl = true
      resolvedUrlCount += 1
    } else if (placed.status === 'unknown') {
      unresolvedUrlCount += 1
    }
  }
  return {
    nodes: depths.flatMap((depth) => columns.get(depth) ?? []),
    edges,
    width,
    height,
    truncated,
    resolvedUrlCount,
    unresolvedUrlCount,
  }
}

/**
 * Reach graph: one user fanning out to the item and every dependency from
 * their sharing trace. The cut is always on a user → item edge, never
 * between two items.
 */
export interface ReachGraphOptions {
  /**
   * True when the traced user is a Portal Administrator (role
   * "org_admin", from the directory user detail or the signed-in
   * identity). An administrator can reach items regardless of sharing,
   * so no sharing-only step is shown as Blocked for them. Null means
   * the administrator status was not established — the sharing trace is
   * shown as-is and the Investigate card says so.
   */
  isAdmin?: boolean | null
  /** Service URL → Portal item id, from buildUrlToItemId(report). */
  urlToItemId?: Map<string, string>
}

export function buildReachGraph(
  trace: UserAccessTrace,
  options: ReachGraphOptions = {},
): ReachGraph {
  interface ReachRow {
    key: string
    title: string
    shortTitle: string
    type: string | null
    status: GraphNodeStatus
    itemId: string | null
    to: string | null
    access: UserTraceAccess
    resolvedFromUrl?: boolean
  }
  const isAdmin = options.isAdmin === true
  // The access the item steps observed, by item id — so a URL step for
  // the same service can adopt it instead of staying Not checked. The
  // backend trace marks an unprobed "url:" step "unknown" ("External
  // address — not checked") even when the service it names is an item in
  // the same trace whose sharing was observed; a probed step already
  // carries its own access (allows when it answered, none when it did not).
  const accessByItemId = new Map<string, UserTraceAccess>()
  const typeByItemId = new Map<string, string | null>()
  for (const step of trace.steps) {
    if (step.kind === 'item' && step.item_id) {
      accessByItemId.set(step.item_id, step.access)
      typeByItemId.set(step.item_id, step.item_type)
    }
  }
  let resolvedUrlCount = 0
  let unresolvedUrlCount = 0
  const rows: ReachRow[] = trace.steps.map((step) => {
    let access = step.access
    let itemId: string | null = step.kind === 'item' ? step.item_id : null
    let to: string | null = step.kind === 'item' && step.item_id ? `/items/${step.item_id}` : null
    let type: string | null = step.item_type
    let resolvedFromUrl = false
    // A URL step the probe answered (allows) or that did not answer
    // (none) already carries a verdict, so it is not unresolved — only
    // a step whose access is still unknown after every resolution counts.
    let unmatchedUrl = false
    if (step.kind === 'url') {
      const matchedId =
        options.urlToItemId?.get(normaliseServiceUrl(step.title)) ??
        options.urlToItemId?.get(serviceUrlBase(step.title))
      const matchedAccess = matchedId ? accessByItemId.get(matchedId) : undefined
      if (matchedId && matchedAccess !== undefined) {
        access = matchedAccess
        itemId = matchedId
        to = `/items/${matchedId}`
        type = typeByItemId.get(matchedId) ?? type
        resolvedFromUrl = true
        resolvedUrlCount += 1
      } else {
        unmatchedUrl = true
      }
    }
    if (isAdmin) access = 'allows'
    if (unmatchedUrl && access === 'unknown') unresolvedUrlCount += 1
    return {
      key: step.node_key,
      title: step.title,
      shortTitle: shortNodeTitle(step.title),
      type,
      status: access === 'allows' ? 'ok' : access === 'none' ? 'broken' : 'unknown',
      itemId,
      to,
      access,
      resolvedFromUrl,
    }
  })
  const height = rows.length * GRAPH_NODE_HEIGHT + (rows.length - 1) * GRAPH_ROW_GAP
  const subjectY = Math.max(0, (height - GRAPH_SUBJECT_NODE_HEIGHT) / 2)
  const subject: PlacedNode = {
    key: `user:${trace.username}`,
    title: trace.username,
    shortTitle: trace.username,
    type: null,
    // The subject is a user, not an item: Not checked is the honest
    // status for a non-admin — the user is not a service the Console
    // contacted. An administrator is shown as Responding — the whole
    // point of the reach view is whether they can get in.
    status: isAdmin ? 'ok' : 'unknown',
    itemId: null,
    to: null,
    subject: true,
    x: 0,
    y: subjectY,
    width: GRAPH_NODE_WIDTH,
    height: GRAPH_SUBJECT_NODE_HEIGHT,
  }
  const nodes: PlacedNode[] = [subject]
  const edges: GraphEdge[] = []
  rows.forEach((row, index) => {
    const node: PlacedNode = {
      ...row,
      x: REACH_COLUMN_X,
      y: index * (GRAPH_NODE_HEIGHT + GRAPH_ROW_GAP),
      width: REACH_NODE_WIDTH,
      height: GRAPH_NODE_HEIGHT,
    }
    nodes.push(node)
    const state: GraphEdgeState =
      row.access === 'allows' ? 'flowing' : row.access === 'none' ? 'cut' : 'unknown'
    edges.push(
      buildEdge(
        `reach-edge-${index}`,
        // Spread the fan-out over the user node's right edge instead of
        // converging all eight lines on its centre point.
        spreadStart(subject, index, rows.length),
        { x: node.x, y: node.y + node.height / 2 },
        state,
        null,
      ),
    )
  })
  return {
    username: trace.username,
    groupCount: trace.subject?.group_count ?? null,
    nodes,
    edges,
    width: REACH_COLUMN_X + REACH_NODE_WIDTH,
    height,
    blocked: isAdmin ? false : rows.some((row) => row.access === 'none'),
    incomplete: isAdmin ? false : trace.verdict === 'incomplete',
    adminOverride: isAdmin,
    resolvedUrlCount,
    unresolvedUrlCount,
  }
}

/** One blocked reach counts as one access problem, plus every broken dependency.
 * An administrator is never counted as blocked by sharing. A blocked reach
 * whose cut is a service address is already counted in brokenDependencies —
 * the same down service is one problem, not two. */
export function countAccessProblems(
  trace: UserAccessTrace | undefined,
  brokenDependencies: number,
  isAdmin = false,
): number {
  const cutIsUrl = trace?.cut_node_key?.startsWith('url:') ?? false
  return (trace?.verdict === 'blocked' && !isAdmin && !cutIsUrl ? 1 : 0) + brokenDependencies
}

/** Verdict line under the reach view when the user is blocked, or null.
 * An administrator has no sharing cut to report. A cut at a service
 * address is a service problem, not a sharing problem, so it says so. */
export function reachVerdictLine(
  trace: UserAccessTrace | undefined,
  isAdmin = false,
): string | null {
  if (!trace || isAdmin || trace.verdict !== 'blocked' || trace.steps.length === 0) return null
  const cut = trace.steps.find((step) => step.is_cut)
  if (!cut) return null
  if (cut.kind === 'url') return `The service address ${cut.title} did not answer when checked.`
  return `No sharing route was observed for ${trace.username} to ${cut.title}.`
}

/** One-sentence summary of the structure graph, for the SVG's accessible name. */
export function structureSummary(graph: StructureGraph, rootTitle: string): string {
  const responding = graph.nodes.filter((node) => node.status === 'ok').length
  const total = graph.nodes.length
  const unverified = total - responding
  // The header summary counts dependencies (everything except the root
  // item), this count counts all items including the root — say both
  // numbers, so the two lines agree without arithmetic.
  const summary = `${rootTitle}: ${total} ${total === 1 ? 'item' : 'items'} connected, ${responding} Responding`
  return unverified
    ? `${summary}, ${unverified} Blocked or not checked (dependencies are the ${total - 1} items after the root).`
    : `${summary}, all shown items inspected.`
}

/** One-sentence summary of the reach graph, for the SVG's accessible name. */
export function reachSummary(graph: ReachGraph): string {
  if (graph.adminOverride) {
    return `${graph.username} is a Portal Administrator and can reach all checked items regardless of sharing.`
  }
  const unreachable = graph.nodes.filter((node) => node.status === 'broken').length
  if (graph.blocked) {
    return `No sharing route was observed for ${graph.username} to ${unreachable} ${unreachable === 1 ? 'item' : 'items'}.`
  }
  return graph.incomplete
    ? `Sharing evidence for ${graph.username} is incomplete.`
    : `Observed sharing allows ${graph.username} to reach all checked items.`
}
