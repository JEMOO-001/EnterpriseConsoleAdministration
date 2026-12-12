import { describe, it } from 'node:test'
import assert from 'node:assert/strict'
import {
  buildChanges,
  buildInvestigate,
  buildProblems,
  buildUserTrace,
  collapseLimitations,
  formatShortDate,
  healthToEasy,
  relativeTime,
  sharingWords,
  shortRecommendation,
} from '../src/features/easy/easy-builders.ts'
import type { UserAccessTrace } from '../src/api/user-trace.ts'
import { normaliseServiceUrl } from '../src/features/easy/item-details/graph-model.ts'
import type { AlertsStatus } from '../src/api/alerts.ts'
import type { IncidentOpenings } from '../src/api/incident-contract.ts'
import type { TraceSummary } from '../src/api/operations-types.ts'
import type { HealthOverview } from '../src/api/types.ts'

function overview(checks: HealthOverview['checks']): HealthOverview {
  return {
    trace_id: 't',
    checked_at: new Date().toISOString(),
    refresh_available_at: new Date().toISOString(),
    status: 'degraded',
    portal_url: 'https://portal.example.com/portal',
    expected_arcgis_version: '11.4',
    target_os: 'Windows',
    cache_seconds: 30,
    checks,
    scope: 'test',
    read_only: true,
  }
}

function check(id: string, status: HealthOverview['checks'][number]['status']) {
  return {
    id,
    name: `Check ${id}`,
    layer: 'portal',
    endpoint: '/portal',
    status,
    checked_at: new Date().toISOString(),
    duration_ms: 42,
    http_status: 200,
    error_class: null,
    message: `${id} is down.`,
    next_step: 'Check the server.',
  }
}

describe('relativeTime', () => {
  it('says just now for the current minute', () => {
    assert.equal(relativeTime(new Date().toISOString()), 'just now')
  })
  it('says minutes ago for an older stamp', () => {
    const stamp = new Date(Date.now() - 4 * 60_000).toISOString()
    assert.equal(relativeTime(stamp), '4 minutes ago')
  })
  it('returns empty for a missing stamp', () => {
    assert.equal(relativeTime(null), '')
  })
})

describe('formatShortDate', () => {
  it('formats an epoch-millisecond date as a short absolute date', () => {
    // 12 Nov 2026, midday UTC; the day/month/year must survive the format.
    assert.match(formatShortDate(Date.UTC(2026, 10, 12, 12)), /12 Nov 2026/)
  })
  it('returns empty for a missing stamp', () => {
    assert.equal(formatShortDate(null), '')
  })
})

describe('sharingWords', () => {
  it('says Nobody (Private) for private items', () => {
    assert.equal(sharingWords('private', []), 'Nobody (Private)')
  })
  it('names the one group for shared items', () => {
    assert.equal(
      sharingWords('shared', [{ id: 'a', title: 'Sample Group' }]),
      'Shared with 1 group (Sample Group)',
    )
  })
  it('counts several groups', () => {
    assert.equal(
      sharingWords('shared', [
        { id: 'a', title: 'One' },
        { id: 'b', title: 'Two' },
      ]),
      'Shared with 2 groups',
    )
  })
})

describe('buildProblems', () => {
  it('ranks broken checks before check checks', () => {
    const problems = buildProblems(
      overview([check('a', 'degraded'), check('b', 'down')]),
      undefined,
      undefined,
    )
    assert.deepEqual(
      problems.map((entry) => entry.id),
      ['health-b', 'health-a'],
    )
    assert.equal(problems[0].severity, 'broken')
    assert.equal(problems[0].investigateTo, '/investigate')
  })
  it('adds an open alert as a broken problem', () => {
    const alerts: AlertsStatus = {
      rules: [
        {
          probe: 'portal',
          revision: 1,
          active_alert: 'alert-1',
          active_since: new Date().toISOString(),
          active_evidence: null,
          last_evaluation: null,
        },
      ],
      checked_at: new Date().toISOString(),
      latest_job_id: null,
    }
    const problems = buildProblems(overview([]), alerts, undefined)
    assert.equal(problems.length, 1)
    assert.equal(problems[0].severity, 'broken')
    assert.equal(problems[0].investigateTo, '/investigate')
  })
  it('returns no problems when everything is healthy', () => {
    const problems = buildProblems(overview([check('a', 'healthy')]), undefined, undefined)
    assert.deepEqual(problems, [])
  })
  it('adds active incident openings', () => {
    const openings: IncidentOpenings = {
      members: [
        {
          id: 'm1',
          verified_opening: true,
          probe: 'sharing',
          opened_at: new Date().toISOString(),
          anchor_id: null,
          current_state: 'active',
          policy_revision: 1,
        },
      ],
      limited: false,
      next_start: 0,
      checked_at: new Date().toISOString(),
    }
    const problems = buildProblems(overview([]), undefined, openings)
    assert.equal(problems.length, 1)
    assert.equal(problems[0].investigateTo, '/investigate')
  })
})

describe('buildChanges', () => {
  it('turns traces into plain change rows, newest first, at most five', () => {
    const traces: TraceSummary[] = Array.from({ length: 7 }, (_, index) => ({
      id: `trace-${index}`,
      operation: index === 0 ? 'content.group_sharing_apply' : 'content.sharing',
      actor: 'portal.admin',
      status: 'succeeded',
      started_at: new Date(Date.now() - index * 60_000).toISOString(),
      finished_at: null,
      duration_ms: 100,
      step_count: 2,
      summary: `Change ${index}`,
      job_id: null,
    }))
    const changes = buildChanges(traces)
    assert.equal(changes.length, 5)
    assert.equal(changes[0].kind, 'sharing')
    assert.equal(changes[1].kind, 'ok')
    assert.equal(changes[0].sentence, 'Change 0')
    assert.equal(changes[0].itemId, null)
  })
  it('marks failed traces as broken', () => {
    const traces: TraceSummary[] = [
      {
        id: 't1',
        operation: 'health check',
        actor: 'portal.admin',
        status: 'failed',
        started_at: new Date().toISOString(),
        finished_at: null,
        duration_ms: 10,
        step_count: 1,
        summary: 'Health check failed.',
        job_id: null,
      },
    ]
    assert.equal(buildChanges(traces)[0].kind, 'broken')
  })
})

describe('buildInvestigate', () => {
  const detail = {
    item: {
      id: 'a'.repeat(32),
      title: 'Sample Web Map',
      item_type: 'Web Map',
      owner: 'portal.admin',
      sharing: 'shared' as const,
      modified_ms: null,
      tags: [],
      url: null,
      portal_item_url: 'https://example.invalid/item',
    },
    references: [],
    data_status: 'parsed' as const,
    notes: [],
    checked_at: new Date().toISOString(),
    scope: 'test',
  }
  const sharing = {
    item_id: 'a'.repeat(32),
    title: 'Sample Web Map',
    sharing: 'shared' as const,
    groups: [{ id: 'b'.repeat(32), title: 'Sample Group' }],
    group_evidence: 'observed' as const,
    groups_truncated: false,
    sharing_complete: false as const,
    effective_access_tested: false as const,
    scope: 'test',
    checked_at: new Date().toISOString(),
    limitations: [],
  }
  function dependencies(broken: boolean) {
    return {
      root_id: 'a'.repeat(32),
      nodes: [
        {
          key: 'c'.repeat(32),
          kind: 'item' as const,
          target: 'c'.repeat(32),
          depth: 1,
          state: broken ? ('unavailable' as const) : ('observed' as const),
          item: {
            id: 'c'.repeat(32),
            title: 'Parcel_Boundaries_2026',
            item_type: 'Feature Service',
            owner: 'Survey_Admin',
            sharing: 'public' as const,
            modified_ms: null,
            tags: [],
            url: null,
            portal_item_url: 'https://example.invalid/layer',
          },
          data_status: 'parsed',
          message: broken ? 'Service unreachable' : '',
        },
      ],
      edges: [],
      truncated: false,
      warnings: [],
      scope: 'test',
      checked_at: new Date().toISOString(),
      max_depth: 3,
      max_nodes: 25,
    }
  }
  it('names an unavailable dependency without claiming it is down', () => {
    const result = buildInvestigate(detail, dependencies(true), sharing, null)
    assert.equal(result.steps.length, 4)
    assert.equal(result.steps[2].state, 'unknown')
    assert.match(result.steps[2].detail, /Parcel_Boundaries_2026/)
    assert.match(result.cause, /evidence is incomplete/)
  })
  it('keeps access unknown when dependency references are present but a sharing check is missing', () => {
    const result = buildInvestigate(detail, dependencies(false), sharing, null)
    assert.equal(result.steps[2].state, 'ok')
    assert.equal(result.steps[3].state, 'unknown')
    assert.match(result.cause, /evidence is incomplete/)
  })
})

describe('buildUserTrace', () => {
  const ITEM = 'a'.repeat(32)
  const DEP = 'b'.repeat(32)
  const GROUP = '1'.repeat(32)
  function trace(overrides: Partial<UserAccessTrace> = {}): UserAccessTrace {
    return {
      item_id: ITEM,
      username: 'bob',
      verdict: 'blocked',
      cut_node_key: DEP,
      cut_title: 'Parcel layer',
      steps: [
        {
          node_key: ITEM,
          item_id: ITEM,
          title: 'Sample Web Map',
          depth: 0,
          path: ['Sample Web Map'],
          kind: 'item',
          access: 'allows',
          how: 'group',
          how_detail: 'Shared with the Sample Group group',
          sentence:
            'bob can open Sample Web Map: it is shared with the Sample Group group, and bob is a member.',
          next_step: 'No sharing change is needed for Sample Web Map.',
          matched_groups: [{ id: GROUP, title: 'Sample Group' }],
          observed_sharing: 'shared',
          item_type: 'Web Map',
          is_cut: false,
        },
        {
          node_key: DEP,
          item_id: DEP,
          title: 'Parcel layer',
          depth: 1,
          path: ['Sample Web Map', 'Parcel layer'],
          kind: 'item',
          access: 'none',
          how: 'none',
          how_detail: 'No sharing route was found',
          sentence:
            'bob cannot reach Parcel layer through sharing: no sharing route was found for bob. This is where the flow cuts.',
          next_step: 'Add bob to one of the groups Parcel layer is shared with.',
          matched_groups: [],
          observed_sharing: 'shared',
          item_type: 'Feature Service',
          is_cut: true,
        },
      ],
      subject: null,
      limitations: ['Sharing prerequisites only; effective access is not tested.'],
      effective_access_tested: false,
      checked_at: new Date().toISOString(),
      scope: 'test',
      ...overrides,
    }
  }

  it('highlights only the first cut and keeps the sentences plain', () => {
    const view = buildUserTrace(trace())
    assert.equal(view.verdict, 'blocked')
    assert.equal(view.cutTitle, 'Parcel layer')
    assert.equal(view.headline, 'bob cannot reach Sample Web Map: the flow cuts at Parcel layer.')
    assert.equal(view.rows.length, 2)
    assert.deepEqual(
      view.rows.map((row) => [row.status, row.isCut]),
      [
        ['ok', false],
        ['broken', true],
      ],
    )
    // The timeline rows carry the item type for the badge; the root is a Web
    // Map and the cut is a Feature Service.
    assert.deepEqual(
      view.rows.map((row) => row.itemType),
      ['Web Map', 'Feature Service'],
    )
    assert.match(view.rows[0].sentence, /bob can open Sample Web Map/)
    assert.match(view.rows[1].sentence, /bob cannot reach Parcel layer/)
    assert.match(view.rows[1].nextStep, /Add bob to one of the groups/)
    assert.equal(view.rows[1].to, `/items/${DEP}`)
    assert.equal(view.fixTo, `/sharing?item=${ITEM}`)
  })

  it('names a service address as the cut when the service did not answer', () => {
    const base = trace()
    const url = 'https://services.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer'
    const urlStep = {
      ...base.steps[0],
      node_key: 'url:imagery',
      item_id: null,
      title: url,
      kind: 'url' as const,
      access: 'none' as const,
      how: 'unknown' as const,
      how_detail: 'Service address did not answer when checked',
      sentence: `${url} is an external service address and it did not answer when checked, so bob cannot use it.`,
      next_step: `Check the service itself: ${url} did not answer when checked. Sharing is not the cause.`,
      is_cut: true,
    }
    const view = buildUserTrace(
      trace({ steps: [base.steps[0], urlStep], cut_node_key: 'url:imagery', cut_title: url }),
    )
    assert.equal(view.verdict, 'blocked')
    assert.equal(view.cutKind, 'url')
    assert.equal(view.cutTitle, url)
    assert.equal(view.rows[1].status, 'broken')
    assert.equal(view.rows[1].isCut, true)
  })

  it('shows a short name for a URL step and keeps the full URL for the tooltip', () => {
    const base = trace()
    const urlStep = {
      ...base.steps[0],
      kind: 'url' as const,
      item_id: null,
      item_type: null,
      title: 'https://portal.example.com/server/rest/services/World_Imagery/MapServer',
    }
    const view = buildUserTrace(trace({ steps: [urlStep] }))
    assert.equal(view.rows[0].title, 'World Imagery / MapServer')
    assert.equal(
      view.rows[0].fullTitle,
      'https://portal.example.com/server/rest/services/World_Imagery/MapServer',
    )
  })

  it('carries no type for a URL step, which is an address, not an item', () => {
    const base = trace()
    const urlStep = { ...base.steps[0], kind: 'url' as const, item_id: null, item_type: null }
    const view = buildUserTrace(trace({ steps: [urlStep] }))
    assert.equal(view.rows[0].kind, 'url')
    assert.equal(view.rows[0].itemType, null)
  })

  it('says the user can reach everything when nothing cuts', () => {
    const view = buildUserTrace(
      trace({
        verdict: 'can_reach',
        cut_node_key: null,
        cut_title: null,
        steps: [
          {
            ...trace().steps[0],
            access: 'allows',
            how: 'group',
            is_cut: false,
          },
        ],
      }),
    )
    assert.equal(view.verdict, 'can_reach')
    assert.equal(view.cutTitle, null)
    assert.equal(
      view.headline,
      'bob can reach Sample Web Map and every dependency through sharing.',
    )
    assert.equal(view.rows[0].isCut, false)
  })

  it('says the check is incomplete when a step is unknown', () => {
    const view = buildUserTrace(
      trace({
        verdict: 'incomplete',
        cut_node_key: null,
        cut_title: null,
        steps: [
          {
            ...trace().steps[0],
            access: 'unknown',
            how: 'unknown',
            how_detail: 'Sharing could not be checked',
            sentence:
              'It is not clear whether bob can open Sample Web Map: Sharing for this item could not be fully checked.',
            is_cut: false,
          },
        ],
      }),
    )
    assert.equal(view.verdict, 'incomplete')
    assert.equal(view.rows[0].status, 'unknown')
    assert.match(view.headline, /could not fully check whether bob can reach/)
  })

  it('shows a Portal Administrator as able to reach, with no cut and no fix to apply', () => {
    const view = buildUserTrace(trace(), { isAdmin: true })
    assert.equal(view.verdict, 'can_reach')
    assert.equal(view.adminOverride, true)
    assert.equal(view.cutTitle, null)
    assert.deepEqual(
      view.rows.map((row) => [row.status, row.isCut]),
      [
        ['ok', false],
        ['ok', false],
      ],
    )
    assert.match(view.headline, /Portal Administrator and can reach/)
    assert.match(view.adminNote ?? '', /sharing is not the deciding factor/)
  })

  it('says so when a blocked user’s administrator status was not established', () => {
    const view = buildUserTrace(trace(), { isAdmin: null })
    assert.equal(view.verdict, 'blocked')
    assert.equal(view.adminOverride, false)
    assert.match(view.adminNote ?? '', /was not established.*does not rule out admin access/)
  })

  it('lets a URL row adopt the access of the item serving that URL', () => {
    const base = trace()
    const url = 'https://portal.example.com/server/rest/services/بحيرة_المنزلة/FeatureServer'
    const urlStep = {
      ...base.steps[1],
      node_key: 'url:feature',
      item_id: null,
      title: url,
      kind: 'url' as const,
      access: 'unknown' as const,
      how: 'unknown' as const,
      how_detail: 'External address — not checked',
      is_cut: false,
    }
    // The item step for Parcel layer is Blocked, so the URL step for the
    // same service is Blocked too — but it now links to the item.
    const view = buildUserTrace(trace({ steps: [...base.steps, urlStep] }), {
      urlToItemId: new Map([[normaliseServiceUrl(url), DEP]]),
    })
    const row = view.rows.find((entry) => entry.key === 'url:feature')
    assert.equal(row?.status, 'broken')
    assert.equal(row?.to, `/items/${DEP}`)
    assert.equal(row?.itemType, 'Feature Service')
  })
})

describe('collapseLimitations', () => {
  it('collapses repeated prerequisite wordings into one short note', () => {
    assert.equal(
      collapseLimitations([
        'checks sharing prerequisites only',
        'a sharing-prerequisite inspection, not a live test of effective user access',
        'does not test sign-in, service security, or effective access',
      ]),
      'Sharing-prerequisite check only — it does not test sign-in, service security, or effective access.',
    )
  })

  it('says nothing when there are no limitations', () => {
    assert.equal(collapseLimitations([]), null)
  })

  it('says "Blocked", not "cannot reach", when a distinct limitation is shown as-is', () => {
    assert.equal(
      collapseLimitations(["A 'cannot reach' step means no sharing route was observed."]),
      "A 'Blocked' step means no sharing route was observed.",
    )
  })

  it('keeps a limitation that says something different, instead of hiding it', () => {
    assert.equal(
      collapseLimitations(['Group membership data is older than one hour.']),
      'Group membership data is older than one hour.',
    )
  })
})

describe('healthToEasy', () => {
  it('uses one vocabulary — Responding / Blocked / Not checked — with no fourth state', () => {
    assert.equal(healthToEasy('healthy'), 'ok')
    assert.equal(healthToEasy('down'), 'broken')
    // A degraded check is Not checked, not "needs checking": the Console
    // cannot say it is responding and cannot say it is blocked.
    assert.equal(healthToEasy('degraded'), 'unknown')
    assert.equal(healthToEasy('unknown'), 'unknown')
  })
})

describe('shortRecommendation', () => {
  it('names the item once, in one clear sentence', () => {
    const text = shortRecommendation('portaladmin', 'بحيرة المنزلة')
    assert.equal(
      text,
      'Add portaladmin to a group بحيرة المنزلة is shared with, or share it with a group portaladmin already belongs to.',
    )
    assert.equal(text.split('بحيرة المنزلة').length - 1, 1)
  })
})
