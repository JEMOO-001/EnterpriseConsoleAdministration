import assert from 'node:assert/strict'
import { describe, it } from 'node:test'
import type { DependencyReport, PortalItem } from '../src/api/content-types.ts'
import type { UserAccessTrace } from '../src/api/user-trace.ts'
import {
  buildReachGraph,
  buildStructureGraph,
  buildUrlToItemId,
  countAccessProblems,
  cubicPoint,
  graphStatusLabel,
  normaliseServiceUrl,
  reachVerdictLine,
  serviceUrlBase,
  shortNodeTitle,
  splitCubic,
  structureSummary,
  reachSummary,
} from '../src/features/easy/item-details/graph-model.ts'

const ROOT = 'a'.repeat(32)
const MAP = 'b'.repeat(32)
const LAYER = 'c'.repeat(32)
const SERVICE = 'd'.repeat(32)

function rootItem(): PortalItem {
  return {
    id: ROOT,
    title: 'Lakes App',
    item_type: 'Web Mapping Application',
    owner: 'portal.admin',
    sharing: 'shared',
    modified_ms: 1000,
    created_ms: 500,
    folder: 'Lakes',
    tags: [],
    url: null,
    portal_item_url: 'https://example.test/home/item.html?id=aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa',
  }
}

function report(): DependencyReport {
  return {
    root_id: ROOT,
    nodes: [
      {
        key: MAP,
        kind: 'item',
        target: MAP,
        depth: 1,
        state: 'observed',
        item: {
          ...rootItem(),
          id: MAP,
          title: 'Lake Manzala Map',
          item_type: 'Web Map',
        },
        data_status: 'parsed',
        message: '',
      },
      {
        key: LAYER,
        kind: 'item',
        target: LAYER,
        depth: 2,
        state: 'observed',
        item: {
          ...rootItem(),
          id: LAYER,
          title: 'Lake Manzala',
          item_type: 'Feature Service',
        },
        data_status: 'parsed',
        message: '',
      },
      {
        key: SERVICE,
        kind: 'url',
        target: 'https://services.test/MapServer',
        depth: 2,
        state: 'unavailable',
        item: null,
        data_status: 'unavailable',
        message: 'Service unreachable',
      },
    ],
    edges: [
      { source: ROOT, target: MAP, path: '$.operationalLayers' },
      { source: MAP, target: LAYER, path: '$.layers' },
      { source: MAP, target: SERVICE, path: '$.layers' },
    ],
    truncated: false,
    warnings: [],
    scope: 'test',
    checked_at: new Date().toISOString(),
    max_depth: 3,
    max_nodes: 25,
  }
}

function trace(overrides: Partial<UserAccessTrace> = {}): UserAccessTrace {
  return {
    item_id: ROOT,
    username: 'bob',
    verdict: 'blocked',
    cut_node_key: MAP,
    cut_title: 'Lake Manzala Map',
    steps: [
      {
        node_key: ROOT,
        item_id: ROOT,
        title: 'Lakes App',
        depth: 0,
        path: ['Lakes App'],
        kind: 'item',
        access: 'allows',
        how: 'group',
        how_detail: 'Shared with AirPorts',
        sentence: 'bob can open Lakes App.',
        next_step: 'No change needed for Lakes App.',
        matched_groups: [],
        observed_sharing: 'shared',
        item_type: 'Web Mapping Application',
        is_cut: false,
      },
      {
        node_key: MAP,
        item_id: MAP,
        title: 'Lake Manzala Map',
        depth: 1,
        path: ['Lakes App', 'Lake Manzala Map'],
        kind: 'item',
        access: 'none',
        how: 'none',
        how_detail: 'No sharing route was found',
        sentence: 'bob cannot reach Lake Manzala Map.',
        next_step: 'Share Lake Manzala Map with AirPorts.',
        matched_groups: [],
        observed_sharing: 'shared',
        item_type: 'Web Map',
        is_cut: true,
      },
      {
        node_key: LAYER,
        item_id: LAYER,
        title: 'Lake Manzala',
        depth: 2,
        path: ['Lakes App', 'Lake Manzala Map', 'Lake Manzala'],
        kind: 'item',
        access: 'none',
        how: 'none',
        how_detail: 'No sharing route was found',
        sentence: 'bob cannot reach Lake Manzala.',
        next_step: 'Share Lake Manzala with AirPorts.',
        matched_groups: [],
        observed_sharing: 'shared',
        item_type: 'Feature Service',
        is_cut: false,
      },
    ],
    subject: {
      username: 'bob',
      status: 'observed',
      disabled: false,
      org_id: null,
      group_count: 1,
      groups_truncated: false,
      checked_at: null,
      notes: [],
    },
    limitations: ['Sharing prerequisites only; effective access is not tested.'],
    effective_access_tested: false,
    checked_at: new Date().toISOString(),
    scope: 'test',
    ...overrides,
  }
}

describe('cubic helpers', () => {
  it('samples a cubic and splits it into two continuous halves', () => {
    const p0 = { x: 0, y: 0 }
    const p1 = { x: 10, y: 0 }
    const p2 = { x: 20, y: 10 }
    const p3 = { x: 30, y: 10 }
    const mid = cubicPoint(p0, p1, p2, p3, 0.5)
    assert.deepEqual(mid, { x: 15, y: 5 })
    const { left, right } = splitCubic(p0, p1, p2, p3, 0.5)
    assert.deepEqual(left[3], mid)
    assert.deepEqual(right[0], mid)
    assert.deepEqual(left[0], p0)
    assert.deepEqual(right[3], p3)
  })
})

describe('buildStructureGraph', () => {
  it('lays the root, map and services out in columns by depth', () => {
    const graph = buildStructureGraph(report(), rootItem())
    assert.equal(graph.nodes.length, 4)
    assert.deepEqual(
      graph.nodes.map((node) => [node.title, node.x]),
      [
        ['Lakes App', 0],
        ['Lake Manzala Map', 356],
        ['Lake Manzala', 712],
        ['https://services.test/MapServer', 712],
      ],
    )
    assert.equal(graph.edges.length, 3)
    assert.ok(graph.edges.every((edge) => edge.state === 'flowing'))
    assert.ok(graph.edges.every((edge) => edge.label === 'contains'))
    assert.equal(graph.truncated, 0)
  })

  it('marks a broken service node broken but never cuts a structural edge', () => {
    const graph = buildStructureGraph(report(), rootItem())
    const service = graph.nodes.find((node) => node.key === SERVICE)
    assert.equal(service?.status, 'broken')
    assert.equal(service?.itemId, null)
    assert.equal(service?.to, null)
    assert.ok(graph.edges.every((edge) => edge.remainderD === null && edge.cut === null))
  })

  it('keeps the root out of the dependency nodes and caps wide columns', () => {
    const many = report()
    many.nodes = Array.from({ length: 8 }, (_, index) => ({
      key: `${index}`.padStart(32, 'e'),
      kind: 'item' as const,
      target: `${index}`.padStart(32, 'e'),
      depth: 1,
      state: 'observed' as const,
      item: { ...rootItem(), id: `${index}`.padStart(32, 'e'), title: `Dep ${index}` },
      data_status: 'parsed',
      message: '',
    }))
    const graph = buildStructureGraph(many, rootItem())
    assert.equal(graph.nodes.filter((node) => node.x === 356).length, 6)
    assert.equal(graph.truncated, 2)
  })

  it('gives structure nodes room for a 3-line short title, reach rows stay compact', () => {
    const graph = buildStructureGraph(report(), rootItem())
    // The node is a column now — title row on top, badge + status row
    // below — so the worst case is three title lines + badge + status
    // row, ~91px at the 13px title cap (a four-line title is ~100px).
    // 136px leaves headroom for the canvas scale at side-by-side
    // widths, with the slack centred.
    assert.ok(graph.nodes.every((node) => node.height === 136))
    assert.ok(graph.nodes.every((node) => node.width === 300))
    assert.equal(graph.height, 2 * 136 + 20)
    const reach = buildReachGraph(trace())
    // Reach rows are one title line: 72px. The subject is taller
    // (96px) so the fan-out edge starts spread instead of bundling.
    assert.ok(reach.nodes.filter((node) => !node.subject).every((node) => node.height === 72))
    assert.ok(reach.nodes.filter((node) => !node.subject).every((node) => node.width === 520))
    assert.equal(reach.nodes.find((node) => node.subject)?.height, 96)
  })

  it('keeps every title segment a whole word, so a title never breaks mid-word', () => {
    // the maintainer's screenshot showed "Permis sion", "Catego ry" and
    // "gis.co m": the node renders one line per " / " segment and the
    // title wraps only at spaces, so each segment must be a whole
    // word (or words) — never a fragment of one.
    const titles = [
      'Editing Control Custom Widget',
      'List Category',
      'Permission Controller',
      'بحيرة المنزلة / FeatureServer / layer 5',
      'World Imagery / MapServer',
      'cdn.arcgis.com / styles / root.json',
    ]
    for (const title of titles) {
      for (const segment of title.split(' / ')) {
        assert.ok(!/\s$/.test(segment))
        assert.ok(segment.length > 0)
      }
      assert.equal(shortNodeTitle(title), title)
    }
    // A service URL shortens to whole segments too.
    assert.equal(
      shortNodeTitle('https://services.test/World_Imagery/MapServer'),
      'World Imagery / MapServer',
    )
  })

  it('orders edges from one source by target row, so their curves do not cross', () => {
    // List MAP's edges bottom-target first: without the ordering fix
    // the top start point would belong to the bottom target.
    const shuffled = report()
    shuffled.edges = [shuffled.edges[0], shuffled.edges[2], shuffled.edges[1]]
    const graph = buildStructureGraph(shuffled, rootItem())
    // MAP fans out to LAYER (top row, y=0) and the service URL (bottom
    // row): the highest start point must belong to the highest target,
    // or the curves cross on their way out of MAP.
    const starts = graph.edges.map((edge) => {
      const match = /^M ([\d.]+) ([\d.]+)/.exec(edge.d)
      assert.ok(match)
      const parts = edge.d.split(' ')
      return { startY: Number(match[2]), endY: Number(parts[parts.length - 1]) }
    })
    const ordered = [...starts].sort((a, b) => a.startY - b.startY)
    const orderedEnds = ordered.map((entry) => entry.endY)
    assert.deepEqual(
      orderedEnds,
      [...orderedEnds].sort((a, b) => a - b),
    )
  })

  it('summarises the structure in one sentence', () => {
    const graph = buildStructureGraph(report(), rootItem())
    assert.equal(
      structureSummary(graph, 'Lakes App'),
      'Lakes App: 4 items connected, 3 Responding, 1 Blocked or not checked (dependencies are the 3 items after the root).',
    )
  })
})

describe('shortNodeTitle', () => {
  it('passes item titles through unchanged', () => {
    assert.equal(shortNodeTitle('Lake Manzala Map'), 'Lake Manzala Map')
  })

  it('turns a service URL into service / server / layer, so layers are distinguishable', () => {
    assert.equal(
      shortNodeTitle(
        'https://portal.example.com/server/rest/services/%D8%A7%D9%84%D9%85%D9%86%D8%B2%D9%84%D8%A9/FeatureServer/5',
      ),
      'المنزلة / FeatureServer / layer 5',
    )
    assert.notEqual(
      shortNodeTitle('https://portal.example.com/server/rest/services/Lakes/FeatureServer/5'),
      shortNodeTitle('https://portal.example.com/server/rest/services/Lakes/FeatureServer/6'),
    )
  })
})

describe('graphStatusLabel', () => {
  it('uses one vocabulary — Responding / Blocked / Not checked — everywhere', () => {
    assert.equal(graphStatusLabel('ok'), 'Responding')
    assert.equal(graphStatusLabel('broken'), 'Blocked')
    // "Not checked" is not a verdict: the Console never contacted the
    // thing. "Unknown" read like a third verdict, which is what the maintainer
    // asked about — if it responds we say Responding, if it does not
    // we say Blocked, and if we never checked we say so plainly.
    assert.equal(graphStatusLabel('unknown'), 'Not checked')
  })
})

describe('service URL resolution', () => {
  const SERVICE_URL = 'https://portal.example.com/server/rest/services/بحيرة_المنزلة/FeatureServer'
  const ENCODED_URL =
    'https://portal.example.com/server/rest/services/%D8%A8%D8%AD%D9%8A%D8%B1%D8%A9_%D8%A7%D9%84%D9%85%D9%86%D8%B2%D9%84%D8%A9/FeatureServer'

  it('treats a percent-encoded Arabic URL and the same URL in Arabic as one service', () => {
    assert.equal(normaliseServiceUrl(ENCODED_URL), normaliseServiceUrl(SERVICE_URL))
    assert.equal(serviceUrlBase(`${SERVICE_URL}/5`), normaliseServiceUrl(SERVICE_URL))
    assert.equal(
      normaliseServiceUrl(`${SERVICE_URL}/`),
      normaliseServiceUrl(
        'HTTPS://PORTAL.EXAMPLE.COM/server/rest/services/بحيرة_المنزلة/FeatureServer',
      ),
    )
  })

  it('maps a service URL and its layer URLs to the Portal item that serves them', () => {
    const r = report()
    r.nodes = [
      {
        key: SERVICE,
        kind: 'item',
        target: SERVICE,
        depth: 1,
        state: 'observed',
        item: {
          ...rootItem(),
          id: SERVICE,
          title: 'بحيرة المنزلة',
          item_type: 'Feature Service',
          url: SERVICE_URL,
        },
        data_status: 'parsed',
        message: '',
      },
    ]
    const byUrl = buildUrlToItemId(r)
    assert.equal(byUrl.get(normaliseServiceUrl(ENCODED_URL)), SERVICE)
    assert.equal(byUrl.get(serviceUrlBase(`${SERVICE_URL}/5`)), SERVICE)
  })

  it('shows a service-URL node with its Portal item status instead of Not checked', () => {
    const r = report()
    r.nodes = [
      {
        key: SERVICE,
        kind: 'item',
        target: SERVICE,
        depth: 1,
        state: 'observed',
        item: {
          ...rootItem(),
          id: SERVICE,
          title: 'بحيرة المنزلة',
          item_type: 'Feature Service',
          url: SERVICE_URL,
        },
        data_status: 'parsed',
        message: '',
      },
      {
        key: 'e'.repeat(32),
        kind: 'url',
        target: ENCODED_URL,
        depth: 2,
        state: 'unverified',
        item: null,
        data_status: 'not_inspected',
        message: 'This reference has not been inspected.',
      },
      {
        key: 'f'.repeat(32),
        kind: 'url',
        target: `${SERVICE_URL}/5`,
        depth: 2,
        state: 'unverified',
        item: null,
        data_status: 'not_inspected',
        message: 'This reference has not been inspected.',
      },
    ]
    r.edges = [
      { source: ROOT, target: SERVICE, path: '$.layers' },
      { source: SERVICE, target: 'e'.repeat(32), path: '$.layers' },
      { source: SERVICE, target: 'f'.repeat(32), path: '$.layers' },
    ]
    const graph = buildStructureGraph(r, rootItem())
    const urlNode = graph.nodes.find((node) => node.key === 'e'.repeat(32))
    const layerNode = graph.nodes.find((node) => node.key === 'f'.repeat(32))
    assert.equal(urlNode?.status, 'ok')
    assert.equal(urlNode?.itemId, SERVICE)
    assert.equal(urlNode?.to, `/items/${SERVICE}`)
    assert.equal(urlNode?.resolvedFromUrl, true)
    assert.equal(layerNode?.status, 'ok')
    assert.equal(graph.resolvedUrlCount, 2)
    assert.equal(graph.unresolvedUrlCount, 0)
  })

  it('counts a URL node with no matching item as unresolved', () => {
    const r = report()
    // The fixture's URL node is unavailable (the probe ran and it did not
    // answer); an unresolved node is one the probe could not check.
    r.nodes.find((node) => node.key === SERVICE)!.state = 'unverified'
    const graph = buildStructureGraph(r, rootItem())
    const service = graph.nodes.find((node) => node.key === SERVICE)
    assert.equal(service?.status, 'unknown')
    assert.equal(graph.unresolvedUrlCount, 1)
    assert.equal(graph.resolvedUrlCount, 0)
  })

  it('does not count a probed URL node as unresolved', () => {
    const answered = report()
    answered.nodes.find((node) => node.key === SERVICE)!.state = 'observed'
    const okGraph = buildStructureGraph(answered, rootItem())
    assert.equal(okGraph.nodes.find((node) => node.key === SERVICE)?.status, 'ok')
    assert.equal(okGraph.unresolvedUrlCount, 0)
    // The fixture's URL node is unavailable: the probe ran and it did not
    // answer, so it is Blocked — not unresolved.
    const blocked = buildStructureGraph(report(), rootItem())
    assert.equal(blocked.nodes.find((node) => node.key === SERVICE)?.status, 'broken')
    assert.equal(blocked.unresolvedUrlCount, 0)
  })
})

describe('buildReachGraph', () => {
  it('spreads the fan-out over the user node instead of converging on one point', () => {
    const graph = buildReachGraph(trace())
    const starts = graph.edges.map((edge) => edge.d.split(' ')[2])
    assert.equal(new Set(starts).size, 3)
    assert.ok(graph.edges.every((edge) => edge.d.startsWith('M 300 ')))
  })
  it('fans the user out to every traced item, cutting only the unreachable edges', () => {
    const graph = buildReachGraph(trace())
    assert.equal(graph.username, 'bob')
    assert.equal(graph.groupCount, 1)
    assert.equal(graph.nodes.length, 4)
    assert.equal(graph.nodes[0].subject, true)
    assert.equal(graph.blocked, true)
    // Every edge starts at the user node: the break is user → item, never
    // between two items.
    assert.ok(graph.edges.every((edge) => edge.d.startsWith('M 300 ')))
    assert.deepEqual(
      graph.edges.map((edge) => edge.state),
      ['flowing', 'cut', 'cut'],
    )
    const cut = graph.edges[1]
    assert.ok(cut.remainderD !== null)
    assert.ok(cut.cut !== null)
    assert.ok(cut.cut.x > 300 && cut.cut.x < 390)
    assert.equal(graph.edges[0].remainderD, null)
  })

  it('flows everywhere when the user can reach everything', () => {
    const ok = trace({
      verdict: 'can_reach',
      cut_node_key: null,
      cut_title: null,
      steps: trace().steps.map((step) => ({ ...step, access: 'allows' as const, is_cut: false })),
    })
    const graph = buildReachGraph(ok)
    assert.equal(graph.blocked, false)
    assert.ok(graph.edges.every((edge) => edge.state === 'flowing'))
    assert.ok(graph.edges.every((edge) => edge.cut === null))
  })

  it('keeps an incomplete trace incomplete even when every known edge is allowed', () => {
    const observed = trace({
      verdict: 'incomplete',
      cut_node_key: null,
      cut_title: null,
      steps: trace().steps.map((step) => ({ ...step, access: 'allows' as const, is_cut: false })),
    })
    assert.equal(reachSummary(buildReachGraph(observed)), 'Sharing evidence for bob is incomplete.')
  })

  it('lets a URL step adopt the access of the item serving that URL', () => {
    const url = 'https://portal.example.com/server/rest/services/بحيرة_المنزلة/FeatureServer'
    const base = trace()
    const urlStep = {
      ...base.steps[0],
      node_key: 'url:feature',
      item_id: null,
      title: url,
      kind: 'url' as const,
      access: 'unknown' as const,
      how: 'unknown' as const,
      how_detail: 'External address — not checked',
      is_cut: false,
    }
    const urlToItemId = new Map([[normaliseServiceUrl(url), base.steps[0].item_id!]])
    const graph = buildReachGraph(trace({ steps: [...base.steps, urlStep] }), { urlToItemId })
    const urlNode = graph.nodes.find((node) => node.key === 'url:feature')
    assert.equal(urlNode?.status, 'ok')
    assert.equal(urlNode?.to, `/items/${base.steps[0].item_id}`)
    assert.equal(graph.resolvedUrlCount, 1)
    assert.equal(graph.unresolvedUrlCount, 0)
  })

  it('shows a Portal Administrator as able to reach everything, regardless of sharing', () => {
    const graph = buildReachGraph(trace(), { isAdmin: true })
    assert.equal(graph.adminOverride, true)
    assert.equal(graph.blocked, false)
    assert.equal(graph.incomplete, false)
    assert.equal(graph.nodes[0].status, 'ok')
    assert.ok(graph.nodes.every((node) => node.status === 'ok'))
    assert.ok(graph.edges.every((edge) => edge.state === 'flowing'))
    assert.equal(
      reachSummary(graph),
      'bob is a Portal Administrator and can reach all checked items regardless of sharing.',
    )
  })

  it('does not assume an administrator when the status was not established', () => {
    const graph = buildReachGraph(trace(), { isAdmin: null })
    assert.equal(graph.adminOverride, false)
    assert.equal(graph.blocked, true)
  })

  it('does not count a probed URL step as unresolved', () => {
    const base = trace()
    const url = 'https://services.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer'
    const answered = {
      ...base.steps[0],
      node_key: 'url:imagery',
      item_id: null,
      title: url,
      kind: 'url' as const,
      access: 'allows' as const,
      how: 'unknown' as const,
      how_detail: 'Service address answered when checked',
      is_cut: false,
    }
    const okGraph = buildReachGraph(trace({ steps: [...base.steps, answered] }))
    assert.equal(okGraph.nodes.find((node) => node.key === 'url:imagery')?.status, 'ok')
    assert.equal(okGraph.unresolvedUrlCount, 0)
    const down = { ...answered, access: 'none' as const, is_cut: true }
    const blockedGraph = buildReachGraph(
      trace({
        steps: [base.steps[0], down],
        verdict: 'blocked',
        cut_node_key: 'url:imagery',
        cut_title: url,
      }),
    )
    assert.equal(blockedGraph.nodes.find((node) => node.key === 'url:imagery')?.status, 'broken')
    assert.equal(blockedGraph.unresolvedUrlCount, 0)
    assert.equal(blockedGraph.blocked, true)
  })

  it('summarises the reach in one sentence', () => {
    assert.equal(
      reachSummary(buildReachGraph(trace())),
      'No sharing route was observed for bob to 2 items.',
    )
  })
})

describe('countAccessProblems', () => {
  it('counts one blocked reach plus every broken dependency', () => {
    assert.equal(countAccessProblems(trace(), 0), 1)
    assert.equal(countAccessProblems(trace(), 2), 3)
    assert.equal(countAccessProblems(undefined, 2), 2)
    assert.equal(countAccessProblems(undefined, 0), 0)
    const ok = trace({ verdict: 'can_reach', cut_node_key: null, cut_title: null })
    assert.equal(countAccessProblems(ok, 0), 0)
  })
  it('does not count a sharing block as a problem for an administrator', () => {
    assert.equal(countAccessProblems(trace(), 0, true), 0)
    assert.equal(countAccessProblems(trace(), 2, true), 2)
  })
  it('does not count a down service address twice', () => {
    const base = trace()
    const url = 'https://services.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer'
    const down = {
      ...base.steps[0],
      node_key: 'url:imagery',
      item_id: null,
      title: url,
      kind: 'url' as const,
      access: 'none' as const,
      how: 'unknown' as const,
      how_detail: 'Service address did not answer when checked',
      is_cut: true,
    }
    const blocked = trace({
      steps: [base.steps[0], down],
      verdict: 'blocked',
      cut_node_key: 'url:imagery',
      cut_title: url,
    })
    // The down address is already one broken dependency; the blocked
    // reach must not add a second problem for the same service.
    assert.equal(countAccessProblems(blocked, 1), 1)
  })
})

describe('reachVerdictLine', () => {
  it('identifies the specific dependency without an observed sharing route', () => {
    assert.equal(
      reachVerdictLine(trace()),
      'No sharing route was observed for bob to Lake Manzala Map.',
    )
  })

  it('names the root when its sharing route was not observed', () => {
    const blockedRoot = trace({
      steps: trace().steps.map((step, index) =>
        index === 0 ? { ...step, access: 'none' as const, is_cut: true } : step,
      ),
    })
    assert.equal(
      reachVerdictLine(blockedRoot),
      'No sharing route was observed for bob to Lakes App.',
    )
  })

  it('says nothing when nothing is blocked', () => {
    assert.equal(reachVerdictLine(undefined), null)
    const ok = trace({ verdict: 'can_reach', cut_node_key: null, cut_title: null })
    assert.equal(reachVerdictLine(ok), null)
  })
  it('says nothing for an administrator, who is not blocked by sharing', () => {
    assert.equal(reachVerdictLine(trace(), true), null)
  })

  it('names a down service address instead of a missing sharing route', () => {
    const base = trace()
    const url = 'https://services.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer'
    const down = {
      ...base.steps[0],
      node_key: 'url:imagery',
      item_id: null,
      title: url,
      kind: 'url' as const,
      access: 'none' as const,
      how: 'unknown' as const,
      how_detail: 'Service address did not answer when checked',
      is_cut: true,
    }
    const blocked = trace({
      steps: [base.steps[0], down],
      verdict: 'blocked',
      cut_node_key: 'url:imagery',
      cut_title: url,
    })
    assert.equal(
      reachVerdictLine(blocked),
      `The service address ${url} did not answer when checked.`,
    )
  })
})
