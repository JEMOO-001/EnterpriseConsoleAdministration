// Plain-word views of the saved Enterprise inventory for Servers > Services, Certificates and
// Gateways. Read only: every value comes from the latest inspection snapshot, nothing is invented,
// and anything the servers did not report stays "Not reported".
import type {
  InventoryCategory,
  InventoryObservation,
  InventoryReport,
  InventoryResource,
} from '../../api/inventory.ts'
import { resourceSummary } from '../inventory/gateway-summary.ts'

export type RowTone = '' | 'ok' | 'warn' | 'bad' | 'info'

export interface ServiceRow {
  key: string
  name: string
  kind: string
  folder: string
  server: string
  word: string
  tone: RowTone
  rank: number
  resource: InventoryResource
}

export interface CertificateRow {
  key: string
  name: string
  where: string
  source: 'catalogue' | 'gateway'
  validUntil: string | null
  daysLeft: number | null
  word: string
  tone: RowTone
  resource: InventoryResource
}

export interface GatewayCheck {
  label: string
  word: string
  tone: RowTone
}

export interface GatewayRow {
  key: string
  name: string
  base: string
  word: string
  tone: RowTone
  note: string | null
  checks: GatewayCheck[]
  resource: InventoryResource
}

export type SectionState = 'ready' | 'empty' | 'not_configured' | 'not_collected'

const DAY_MS = 86_400_000

function fact(resource: InventoryResource, name: string): string {
  const value = resource.facts[name]
  return value && value !== 'Unknown' ? value : 'Not reported'
}

/** Whether a section has resources, an empty catalog, or was never set up / never inspected. */
export function sectionState(
  report: InventoryReport | null | undefined,
  category: InventoryCategory,
): SectionState {
  if (!report) return 'not_collected'
  if (report.resources.some((resource) => resource.category === category)) return 'ready'
  const catalogs = report.catalogs.filter((catalog) => catalog.category === category)
  if (!catalogs.length) return category === 'gateways' ? 'not_configured' : 'not_collected'
  if (catalogs.every((catalog) => catalog.observation.availability === 'not_configured'))
    return 'not_configured'
  return 'empty'
}

function serviceStatus(
  configured: string,
  runtime: string,
): Pick<ServiceRow, 'word' | 'tone' | 'rank'> {
  if (runtime === 'STARTED') return { word: 'Running', tone: 'ok', rank: 3 }
  if (runtime === 'STOPPED')
    return configured === 'STOPPED'
      ? { word: 'Stopped on purpose', tone: '', rank: 2 }
      : { word: 'Stopped', tone: 'bad', rank: 0 }
  return { word: 'Not reported', tone: 'warn', rank: 1 }
}

/** Stopped services first, then unreported ones, then everything running, by name. */
export function servicesView(report: InventoryReport | null | undefined): ServiceRow[] {
  const rows = (report?.resources ?? [])
    .filter((resource) => resource.category === 'services')
    .map((resource) => {
      const configured = resource.facts['Configured state'] ?? 'Unknown'
      const runtime = resource.facts['Runtime state'] ?? 'Unknown'
      return {
        key: resource.key,
        name: resource.name,
        kind: fact(resource, 'Type'),
        folder: resource.facts.Folder ?? 'Root',
        server: resource.target,
        ...serviceStatus(configured, runtime),
        resource,
      }
    })
  return rows.sort((a, b) => a.rank - b.rank || a.name.localeCompare(b.name))
}

function daysUntil(value: string | null, now: number): number | null {
  if (!value) return null
  const end = Date.parse(value)
  if (!Number.isFinite(end)) return null
  return Math.floor((end - now) / DAY_MS)
}

const CATALOGUE_WORDS: Record<string, [string, RowTone]> = {
  CERTIFICATE_CATALOGUE_EXPIRED: ['Expired', 'bad'],
  CERTIFICATE_CATALOGUE_NOT_YET_VALID: ['Not valid yet', 'warn'],
  CERTIFICATE_EXPIRY_CRITICAL: ['Under 7 days', 'bad'],
  CERTIFICATE_EXPIRY_WARNING: ['Soon', 'warn'],
}

function certificateWord(
  observation: InventoryObservation | undefined,
  daysLeft: number | null,
): [string, RowTone] {
  // A saved check can be old: if the date has passed since, say so instead of the stored "Fine".
  if (daysLeft !== null && daysLeft < 0) return ['Expired', 'bad']
  if (!observation) return ['Not reported', 'warn']
  const named = observation.failure ? CATALOGUE_WORDS[observation.failure] : undefined
  if (named) return named
  if (observation.health === 'healthy') {
    if (daysLeft !== null && daysLeft < 7) return ['Under 7 days', 'bad']
    if (daysLeft !== null && daysLeft < 30) return ['Soon', 'warn']
    return ['Fine', 'ok']
  }
  return ['Not reported', 'warn']
}

/**
 * Certificates from the Portal/Server catalogues plus the one each gateway presented on a verified
 * connection. Soonest expiry first; certificates without dates last.
 */
export function certificatesView(
  report: InventoryReport | null | undefined,
  now = Date.now(),
): CertificateRow[] {
  const rows: CertificateRow[] = []
  for (const resource of report?.resources ?? []) {
    if (resource.category === 'certificates') {
      const until = fact(resource, 'Valid until')
      const validUntil = until === 'Not reported' ? null : until
      const daysLeft = daysUntil(validUntil, now)
      const [word, tone] = certificateWord(resource.observations[0], daysLeft)
      rows.push({
        key: resource.key,
        name: resource.name,
        where: `${resource.target} · certificate store`,
        source: 'catalogue',
        validUntil,
        daysLeft,
        word,
        tone,
        resource,
      })
    } else if (resource.category === 'gateways') {
      const until = fact(resource, 'TLS valid until')
      const validUntil = until === 'Not reported' ? null : until
      const daysLeft = daysUntil(validUntil, now)
      const observation = resource.observations.find(
        (o) => o.source === 'network/configured-gateway/tls-certificate',
      )
      const [word, tone] = certificateWord(observation, daysLeft)
      rows.push({
        key: `${resource.key}:certificate`,
        name: resource.name,
        where: 'Gateway · presented on connection',
        source: 'gateway',
        validUntil,
        daysLeft,
        word,
        tone,
        resource,
      })
    }
  }
  return rows.sort(
    (a, b) =>
      (a.daysLeft ?? Number.MAX_SAFE_INTEGER) - (b.daysLeft ?? Number.MAX_SAFE_INTEGER) ||
      a.name.localeCompare(b.name),
  )
}

function checkWord(
  observations: InventoryObservation[],
  source: string,
  label: string,
  good: string,
): GatewayCheck {
  const found = observations.find((o) => o.source === source)
  if (!found) return { label, word: 'Not checked', tone: '' }
  if (found.health === 'healthy') return { label, word: good, tone: 'ok' }
  if (found.health === 'degraded' || found.health === 'down')
    return { label, word: 'Problem', tone: found.health === 'down' ? 'bad' : 'warn' }
  return { label, word: 'Not established', tone: 'warn' }
}

function certificateCheck(
  observations: InventoryObservation[],
  failure: string | null,
): GatewayCheck {
  if (failure === 'CERTIFICATE_EXPIRY_CRITICAL')
    return { label: 'Certificate', word: 'Under 7 days', tone: 'bad' }
  if (failure === 'CERTIFICATE_EXPIRY_WARNING')
    return { label: 'Certificate', word: 'Expires soon', tone: 'warn' }
  return checkWord(
    observations,
    'network/configured-gateway/tls-certificate',
    'Certificate',
    'Valid 30+ days',
  )
}

const HEALTH_WORD: Record<string, [string, RowTone]> = {
  healthy: ['Fine', 'ok'],
  degraded: ['Needs a look', 'warn'],
  down: ['Not working', 'bad'],
  unknown: ['Unknown', 'warn'],
}

/** Configured gateways (Web Adaptors / reverse proxies) with their DNS, TLS and certificate checks. */
export function gatewaysView(report: InventoryReport | null | undefined): GatewayRow[] {
  return (report?.resources ?? [])
    .filter((resource) => resource.category === 'gateways')
    .map((resource) => {
      const summary = resourceSummary(resource)
      const [word, tone] = HEALTH_WORD[summary.health] ?? HEALTH_WORD.unknown
      const certificate = resource.observations.find(
        (o) => o.source === 'network/configured-gateway/tls-certificate',
      )
      const protocol = resource.facts['TLS protocol']
      return {
        key: resource.key,
        name: resource.name,
        base: resource.facts['Configured base'] ?? resource.target,
        word,
        tone,
        note: summary.note,
        checks: [
          checkWord(
            resource.observations,
            'network/configured-gateway/dns',
            'Name resolves',
            'Yes',
          ),
          checkWord(
            resource.observations,
            'network/configured-gateway/tls',
            'Secure connection',
            protocol ? `Yes · ${protocol}` : 'Yes',
          ),
          certificateCheck(resource.observations, certificate?.failure ?? null),
        ],
        resource,
      }
    })
    .sort((a, b) => a.name.localeCompare(b.name))
}

/** Case-insensitive match on the words a person would type. */
export function matches(query: string, ...fields: string[]): boolean {
  const words = query.trim().toLowerCase().split(/\s+/).filter(Boolean)
  const haystack = fields.join(' ').toLowerCase()
  return words.every((word) => haystack.includes(word))
}

export function shortDate(value: string | null): string {
  if (!value) return 'Not reported'
  const time = Date.parse(value)
  return Number.isFinite(time)
    ? new Date(time).toLocaleDateString(undefined, {
        year: 'numeric',
        month: 'short',
        day: 'numeric',
      })
    : 'Not reported'
}
