import type { SessionLength, SessionPreset, SetupStatus, SetupTarget } from '../../api/setup.ts'

/** Plain rules for Settings > Session and the first-run setup. No React here, so tests can run it. */

export interface SessionChoice {
  preset: SessionPreset
  title: string
  detail: string
}

export const SESSION_CHOICES: SessionChoice[] = [
  {
    preset: 'short',
    title: 'Short (safest)',
    detail: 'Signs you out after 15 minutes without use, and after 1 hour at most.',
  },
  {
    preset: 'workday',
    title: 'Work day',
    detail: 'Signs you out after 1 hour without use, and after 8 hours at most.',
  },
  {
    preset: 'browser',
    title: 'While the browser is open',
    detail:
      'Stays signed in while this browser stays open, up to 12 hours. Closing the browser signs you out.',
  },
]

function plural(count: number, word: string): string {
  return `${count} ${word}${count === 1 ? '' : 's'}`
}

export function sessionSentence(session: SessionLength): string {
  const idle =
    session.idle_minutes % 60 === 0
      ? plural(session.idle_minutes / 60, 'hour')
      : plural(session.idle_minutes, 'minute')
  return `Signs you out after ${idle} without use, and after ${plural(session.max_hours, 'hour')} at most.`
}

const OVERRIDE_NAMES: Record<string, { what: string; variable: string }> = {
  portal_url: { what: 'The Portal address', variable: 'CONSOLE_PORTAL_URL' },
  inventory_targets: {
    what: 'The Server and gateway addresses',
    variable: 'CONSOLE_INVENTORY_TARGETS',
  },
  session_idle_minutes: { what: 'The session length', variable: 'CONSOLE_SESSION_IDLE_MINUTES' },
  session_max_hours: { what: 'The session length', variable: 'CONSOLE_SESSION_MAX_HOURS' },
}

/** One sentence per setting that the backend .env (or environment) pins, so this page cannot change it. */
export function overrideNotes(
  status: Pick<SetupStatus, 'environment_overrides'>,
  keys?: string[],
): string[] {
  const pinned = new Map<string, string[]>()
  for (const key of status.environment_overrides) {
    const name = OVERRIDE_NAMES[key]
    if (!name || (keys && !keys.includes(key))) continue
    pinned.set(name.what, [...(pinned.get(name.what) ?? []), name.variable])
  }
  return [...pinned].map(
    ([what, variables]) =>
      `${what} is set by ${variables.join(' and ')} in the backend .env file, which wins over this page. ` +
      `Remove ${variables.length > 1 ? 'those lines' : 'that line'} and restart the Console to manage it here.`,
  )
}

export type TargetKind = SetupTarget['kind']

export function emptyTarget(kind: TargetKind): SetupTarget {
  return kind === 'server'
    ? { key: '', kind, label: '', public_url: '', admin_url: '' }
    : { key: '', kind, label: '', public_url: '' }
}

/** A short id from a name: "Hosting Server 1" -> "hosting-server-1". */
export function keyFromLabel(label: string): string {
  const slug = label
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '')
    .slice(0, 48)
  return /^[a-z]/.test(slug) ? slug : slug ? `s-${slug}`.slice(0, 48) : ''
}

function httpsProblem(value: string, what: string): string | null {
  let parsed: URL
  try {
    parsed = new URL(value)
  } catch {
    return `${what} must be a full address that starts with https://`
  }
  if (parsed.protocol !== 'https:') return `${what} must start with https://`
  if (parsed.username || parsed.password) return `${what} must not contain a user name or password.`
  if (value.includes('?') || value.includes('#')) return `${what} must not contain ? or #.`
  return null
}

/** What is wrong with one entry, in words. The backend checks the same rules again on save. */
export function targetProblems(target: SetupTarget, all: SetupTarget[]): string[] {
  const problems: string[] = []
  if (!target.label.trim()) problems.push('Give it a name.')
  if (!/^[a-z][a-z0-9_-]{0,47}$/.test(target.key))
    problems.push('The id must start with a letter and use only lowercase letters, digits, - or _.')
  else if (all.filter((other) => other.key === target.key).length > 1)
    problems.push('Another entry already uses this id.')
  const publicProblem = httpsProblem(target.public_url.trim(), 'The address')
  if (publicProblem) problems.push(publicProblem)
  if (target.kind === 'server') {
    const adminProblem = httpsProblem((target.admin_url ?? '').trim(), 'The admin address')
    if (adminProblem) problems.push(adminProblem)
    const sameServer = all.filter(
      (other) => other.kind === 'server' && other.public_url.trim() === target.public_url.trim(),
    )
    if (!publicProblem && sameServer.length > 1)
      problems.push('Another server already uses this address.')
  }
  return problems
}

/** The entries as the backend expects them: trimmed, and no admin address on a gateway. */
export function cleanTargets(targets: SetupTarget[]): SetupTarget[] {
  return targets.map((target) => {
    const base = {
      key: target.key.trim(),
      kind: target.kind,
      label: target.label.trim(),
      public_url: target.public_url.trim(),
    }
    return target.kind === 'server' ? { ...base, admin_url: (target.admin_url ?? '').trim() } : base
  })
}

/** The list a user edits: what is saved here, or else what the Console is using now. */
export function editableTargets(status: SetupStatus): SetupTarget[] {
  const source = status.saved_targets.length ? status.saved_targets : status.targets
  return source.map((target) => ({ ...target, admin_url: target.admin_url ?? undefined }))
}

export const WIZARD_STEPS = [
  { id: 'portal', label: 'Portal' },
  { id: 'signin', label: 'Sign in' },
  { id: 'servers', label: 'Servers' },
  { id: 'gateways', label: 'Gateways' },
  { id: 'finish', label: 'Finish' },
] as const

export type WizardStep = (typeof WIZARD_STEPS)[number]['id']

export function wizardStep(value: string | null): WizardStep {
  return WIZARD_STEPS.some((step) => step.id === value) ? (value as WizardStep) : 'portal'
}
