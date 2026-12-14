import assert from 'node:assert/strict'
import test from 'node:test'
import type { SetupStatus, SetupTarget } from '../src/api/setup.ts'
import {
  cleanTargets,
  editableTargets,
  emptyTarget,
  keyFromLabel,
  overrideNotes,
  sessionSentence,
  targetProblems,
  wizardStep,
} from '../src/features/jean/setup-model.ts'

const server: SetupTarget = {
  key: 'hosting',
  kind: 'server',
  label: 'Hosting server',
  public_url: 'https://gis.example.com/server',
  admin_url: 'https://gis-host.example.com:6443/arcgis/admin',
}
const gateway: SetupTarget = {
  key: 'portal-gw',
  kind: 'gateway',
  label: 'Portal web adaptor',
  public_url: 'https://gis.example.com/portal',
}

function status(overrides: Partial<SetupStatus> = {}): SetupStatus {
  return {
    configured: true,
    portal_url: 'https://gis.example.com/portal',
    saved_portal_url: null,
    source: 'app-store',
    restart_needed: false,
    session: { idle_minutes: 15, max_hours: 1, preset: 'short', source: 'default' },
    targets: [],
    saved_targets: [],
    environment_overrides: [],
    ...overrides,
  }
}

test('session sentence reads in plain words', () => {
  assert.equal(
    sessionSentence({ idle_minutes: 15, max_hours: 1, preset: 'short', source: 'default' }),
    'Signs you out after 15 minutes without use, and after 1 hour at most.',
  )
  assert.equal(
    sessionSentence({ idle_minutes: 720, max_hours: 12, preset: 'browser', source: 'app-store' }),
    'Signs you out after 12 hours without use, and after 12 hours at most.',
  )
})

test('settings pinned by .env are explained once, only for the asked keys', () => {
  const notes = overrideNotes(
    status({ environment_overrides: ['session_idle_minutes', 'session_max_hours', 'portal_url'] }),
    ['session_idle_minutes', 'session_max_hours'],
  )
  assert.equal(notes.length, 1)
  assert.match(notes[0], /CONSOLE_SESSION_IDLE_MINUTES/)
  assert.deepEqual(overrideNotes(status(), ['portal_url']), [])
})

test('a good server and gateway pass; problems are named in words', () => {
  assert.deepEqual(targetProblems(server, [server, gateway]), [])
  assert.deepEqual(targetProblems(gateway, [server, gateway]), [])
  const bad = {
    ...server,
    key: '1st',
    public_url: 'http://gis.example.com/server?x=1',
    admin_url: '',
  }
  const problems = targetProblems(bad, [bad])
  assert.equal(problems.length, 3)
  assert.match(problems[1], /https/)
  const twin = { ...server, key: 'other' }
  assert.match(targetProblems(twin, [server, twin]).join(' '), /already uses this address/)
  assert.match(
    targetProblems(server, [server, { ...gateway, key: 'hosting' }]).join(' '),
    /already uses this id/,
  )
})

test('ids come from names, and saved entries are trimmed with no admin on gateways', () => {
  assert.equal(keyFromLabel('Hosting Server 1'), 'hosting-server-1')
  assert.equal(keyFromLabel('2nd site'), 's-2nd-site')
  assert.equal(keyFromLabel('!!!'), '')
  const cleaned = cleanTargets([{ ...gateway, label: ' GW ', admin_url: 'https://x' }])
  assert.deepEqual(cleaned, [
    { key: 'portal-gw', kind: 'gateway', label: 'GW', public_url: gateway.public_url },
  ])
  assert.equal(emptyTarget('gateway').admin_url, undefined)
})

test('the editor starts from saved addresses, else the ones in use', () => {
  assert.deepEqual(
    editableTargets(status({ targets: [server] })).map((t) => t.key),
    ['hosting'],
  )
  assert.deepEqual(
    editableTargets(status({ targets: [server], saved_targets: [gateway] })).map((t) => t.key),
    ['portal-gw'],
  )
})

test('unknown wizard steps fall back to the first one', () => {
  assert.equal(wizardStep('gateways'), 'gateways')
  assert.equal(wizardStep('nope'), 'portal')
  assert.equal(wizardStep(null), 'portal')
})
