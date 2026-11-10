import type { DependencyReport } from './content-types.ts'

export const sharingReasons = {
  public_dependency: {
    state: 'compatible',
    text: 'The dependency is public. Its broad sharing label covers this link’s audience.',
  },
  organization_dependency: {
    state: 'compatible',
    text: 'Both items have organization sharing in this Portal.',
  },
  public_audience_gap: {
    state: 'review',
    text: 'A public item references an item that is not public. Review the intended audience for the dependency.',
  },
  organization_audience_gap: {
    state: 'review',
    text: 'An organization item references a private or group-shared item. Its sharing may not cover everyone in the organization.',
  },
  metadata_unavailable: {
    state: 'unknown',
    text: 'Sharing could not be verified for both ends of this link. External service URLs are recorded without contacting them.',
  },
  group_or_private_audience: {
    state: 'unknown',
    text: 'Broad labels cannot compare private or group audiences. Investigate the intended user’s group memberships and access.',
  },
} as const

export interface DependencySharingCheck {
  source: string
  target: string
  state: 'compatible' | 'review' | 'unknown'
  reason: keyof typeof sharingReasons
}

export function dependencySharingChecks(report: DependencyReport): DependencySharingCheck[] | null {
  const value: unknown = report.sharing_checks
  if (value === undefined || value === null) return null
  const refuse = (): never => {
    throw new Error('The dependency sharing review could not be verified.')
  }
  if (
    !Array.isArray(value) ||
    value.length > 80 ||
    !Array.isArray(report.edges) ||
    report.edges.length > 80 ||
    !Array.isArray(report.nodes) ||
    report.nodes.length > 25
  )
    return refuse()
  const key = (input: unknown): input is string =>
    typeof input === 'string' && /^(?:[a-f0-9]{32}|url:[a-f0-9]{20})$/.test(input)
  const keys = new Set<string>()
  for (const node of report.nodes) {
    if (!node || !key(node.key) || keys.has(node.key)) return refuse()
    keys.add(node.key)
  }
  const pairs = new Set<string>()
  for (const edge of report.edges) {
    if (!edge || !keys.has(edge.source) || !keys.has(edge.target)) return refuse()
    pairs.add(`${edge.source}:${edge.target}`)
  }
  if (value.length !== pairs.size) return refuse()
  const seen = new Set<string>()
  return value.map((candidate: unknown) => {
    if (!candidate || typeof candidate !== 'object' || Array.isArray(candidate)) return refuse()
    const row = candidate as Record<string, unknown>
    if (!key(row.source) || !key(row.target) || typeof row.reason !== 'string') return refuse()
    if (!Object.hasOwn(sharingReasons, row.reason)) return refuse()
    const reason = row.reason as DependencySharingCheck['reason']
    const pair = `${row.source}:${row.target}`
    if (row.state !== sharingReasons[reason].state || !pairs.has(pair) || seen.has(pair))
      return refuse()
    seen.add(pair)
    return { source: row.source, target: row.target, state: sharingReasons[reason].state, reason }
  })
}
