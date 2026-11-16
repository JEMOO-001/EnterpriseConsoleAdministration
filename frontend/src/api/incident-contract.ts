import {
  id,
  integer,
  object,
  probe,
  refused,
  time,
  instant,
  PREVIEW_LIFETIME_US,
} from './alert-contract-values.ts'
import { MAX_ALERT_REVISION } from './alert-archive-contract.ts'

export type IncidentAction = 'create' | 'note' | 'resolve'
export type IncidentStatus = 'open' | 'resolved'
export interface IncidentMember {
  id: string
  verified_opening: boolean
  probe: 'portal' | 'sharing' | null
  opened_at: string | null
  anchor_id: string | null
  current_state: 'active' | 'not_current' | 'unknown'
  policy_revision: number | null
}
export interface IncidentSummary {
  id: string
  title: string
  revision: number
  status: IncidentStatus
  member_count: number
  created_at: string
  updated_at: string
}
export interface IncidentRecord {
  id: string
  incident_id: string
  revision: number
  action: IncidentAction
  status: IncidentStatus
  changed_at: string
  title: string
  note: string | null
  members: IncidentMember[]
}
export interface IncidentPreview {
  id: string
  incident_id: string
  revision: number
  action: IncidentAction
  proposed_status: IncidentStatus
  title: string
  note: string | null
  members: IncidentMember[]
  created_at: string
  expires_at: string
  state: 'preview' | 'applied' | 'expired'
  result: IncidentRecord | null
}
export interface IncidentsPage {
  incidents: IncidentSummary[]
  next_start: number
  checked_at: string
}
export interface IncidentOpenings {
  members: IncidentMember[]
  limited: boolean
  next_start: number
  checked_at: string
}
export interface IncidentDetail {
  incident: IncidentSummary
  members: IncidentMember[]
  events: IncidentRecord[]
  next_start: number
  checked_at: string
}
export type IncidentChoice =
  | { action: 'create'; revision: 0; title: string; member_ids: string[] }
  | { action: 'note' | 'resolve'; revision: number; incident_id: string; note: string }

export function text(value: unknown, maximum: number, multiline = false): string {
  if (
    typeof value !== 'string' ||
    !value.trim() ||
    Array.from(value).length > maximum ||
    /[\p{Cc}\p{Cf}\p{Cs}]/u.test(multiline ? value.replace(/[\n\t]/g, '') : value)
  )
    throw refused()
  return value.trim()
}
const action = (value: unknown): IncidentAction => {
  if (value !== 'create' && value !== 'note' && value !== 'resolve') throw refused()
  return value
}
const status = (value: unknown): IncidentStatus => {
  if (value !== 'open' && value !== 'resolved') throw refused()
  return value
}
function array<T>(value: unknown, parse: (value: unknown) => T, maximum: number, minimum = 0): T[] {
  if (!Array.isArray(value) || value.length < minimum || value.length > maximum) throw refused()
  return value.map(parse)
}
function unique<T extends { id: string }>(values: T[]) {
  if (new Set(values.map((value) => value.id)).size !== values.length) throw refused()
  return values
}
export function member(value: unknown): IncidentMember {
  const row = object(value)
  if (
    typeof row.verified_opening !== 'boolean' ||
    !['active', 'not_current', 'unknown'].includes(String(row.current_state)) ||
    typeof row.current_state !== 'string'
  )
    throw refused()
  const result: IncidentMember = {
    id: id(row.id),
    verified_opening: row.verified_opening,
    probe: row.probe === null ? null : probe(row.probe),
    opened_at: row.opened_at === null ? null : time(row.opened_at),
    anchor_id: row.anchor_id === null ? null : id(row.anchor_id),
    current_state: row.current_state as IncidentMember['current_state'],
    policy_revision:
      row.policy_revision === null ? null : integer(row.policy_revision, 1, MAX_ALERT_REVISION),
  }
  if (
    result.verified_opening
      ? result.probe === null || result.opened_at === null || result.anchor_id === null
      : result.probe !== null ||
        result.opened_at !== null ||
        result.anchor_id !== null ||
        result.policy_revision !== null ||
        result.current_state !== 'unknown'
  )
    throw refused()
  if ((result.current_state !== 'unknown') !== (result.policy_revision !== null)) throw refused()
  return result
}
function members(value: unknown) {
  return unique(array(value, member, 10, 1))
}
export function summary(value: unknown): IncidentSummary {
  const row = object(value)
  const result: IncidentSummary = {
    id: id(row.id),
    title: text(row.title, 120),
    revision: integer(row.revision, 1, 101),
    status: status(row.status),
    member_count: integer(row.member_count, 1, 10),
    created_at: time(row.created_at),
    updated_at: time(row.updated_at),
  }
  if (
    Date.parse(result.created_at) > Date.parse(result.updated_at) ||
    (result.status === 'open' ? result.revision > 100 : result.revision < 2)
  )
    throw refused()
  return result
}
export function incidentRecord(value: unknown): IncidentRecord {
  const row = object(value)
  const result: IncidentRecord = {
    id: id(row.id),
    incident_id: id(row.incident_id),
    revision: integer(row.revision, 1, 101),
    action: action(row.action),
    status: status(row.status),
    changed_at: time(row.changed_at),
    title: text(row.title, 120),
    note: row.note === null ? null : text(row.note, 1000, true),
    members: members(row.members),
  }
  if (
    result.status !== (result.action === 'resolve' ? 'resolved' : 'open') ||
    result.members.some(
      (member) =>
        member.opened_at !== null && instant(member.opened_at) > instant(result.changed_at),
    ) ||
    (result.action === 'create'
      ? result.id !== result.incident_id ||
        result.revision !== 1 ||
        result.note !== null ||
        result.members.some((member) => !member.verified_opening)
      : result.revision < 2 || result.note === null) ||
    (result.action !== 'resolve' && result.revision > 100)
  )
    throw refused()
  return result
}
const memberKeys = [
  'id',
  'verified_opening',
  'probe',
  'opened_at',
  'anchor_id',
  'current_state',
  'policy_revision',
] as const
const sameMembers = (left: IncidentMember[], right: IncidentMember[]) =>
  left.length === right.length &&
  left.every((value, index) => memberKeys.every((key) => value[key] === right[index][key]))
export function incidentResultMatches(result: IncidentRecord, preview: IncidentPreview): boolean {
  return (
    result.id === preview.id &&
    result.incident_id === preview.incident_id &&
    result.revision === preview.revision + 1 &&
    result.action === preview.action &&
    result.status === preview.proposed_status &&
    result.title === preview.title &&
    result.note === preview.note &&
    sameMembers(result.members, preview.members) &&
    instant(result.changed_at) >= instant(preview.created_at) &&
    instant(result.changed_at) < instant(preview.expires_at)
  )
}
export function incidentPreview(value: unknown): IncidentPreview {
  const row = object(value)
  if (
    !['preview', 'applied', 'expired'].includes(String(row.state)) ||
    typeof row.state !== 'string'
  )
    throw refused()
  const result: IncidentPreview = {
    id: id(row.id),
    incident_id: id(row.incident_id),
    revision: integer(row.revision, 0, 100),
    action: action(row.action),
    proposed_status: status(row.proposed_status),
    title: text(row.title, 120),
    note: row.note === null ? null : text(row.note, 1000, true),
    members: members(row.members),
    created_at: time(row.created_at),
    expires_at: time(row.expires_at),
    state: row.state as IncidentPreview['state'],
    result: row.result === null ? null : incidentRecord(row.result),
  }
  if (
    result.proposed_status !== (result.action === 'resolve' ? 'resolved' : 'open') ||
    instant(result.expires_at) - instant(result.created_at) !== PREVIEW_LIFETIME_US ||
    result.members.some(
      (member) =>
        member.opened_at !== null && instant(member.opened_at) > instant(result.created_at),
    ) ||
    (result.action === 'create'
      ? result.id !== result.incident_id ||
        result.revision !== 0 ||
        result.note !== null ||
        result.members.some((member) => !member.verified_opening)
      : result.revision < 1 || result.note === null) ||
    (result.action === 'note' && result.revision >= 100) ||
    (result.state === 'applied'
      ? result.result === null || !incidentResultMatches(result.result, result)
      : result.result !== null)
  )
    throw refused()
  return result
}
export function incidentReceipt(receipt: IncidentPreview, original: IncidentPreview) {
  if (
    receipt.id !== original.id ||
    receipt.incident_id !== original.incident_id ||
    receipt.revision !== original.revision ||
    receipt.action !== original.action ||
    receipt.proposed_status !== original.proposed_status ||
    receipt.title !== original.title ||
    receipt.note !== original.note ||
    !sameMembers(receipt.members, original.members) ||
    receipt.created_at !== original.created_at ||
    receipt.expires_at !== original.expires_at ||
    (original.state === 'applied' &&
      (receipt.state !== 'applied' ||
        JSON.stringify(receipt.result) !== JSON.stringify(original.result))) ||
    (receipt.state === 'applied'
      ? receipt.result === null || !incidentResultMatches(receipt.result, original)
      : !['preview', 'expired'].includes(receipt.state) || receipt.result !== null)
  )
    throw refused()
  return receipt
}
export function normalizeChoice(choice: IncidentChoice): IncidentChoice {
  object(choice)
  if (choice.action === 'create') {
    const ids = array(choice.member_ids, id, 10, 1).sort()
    if (choice.revision !== 0 || new Set(ids).size !== ids.length) throw refused()
    return { action: 'create', revision: 0, title: text(choice.title, 120), member_ids: ids }
  }
  if (choice.action !== 'note' && choice.action !== 'resolve') throw refused()
  return {
    action: choice.action,
    revision: integer(choice.revision, 1, choice.action === 'note' ? 99 : 100),
    incident_id: id(choice.incident_id),
    note: text(choice.note, 1000, true),
  }
}
export function previewMatchesChoice(preview: IncidentPreview, choice: IncidentChoice) {
  return (
    preview.action === choice.action &&
    preview.revision === choice.revision &&
    preview.state === 'preview' &&
    preview.result === null &&
    (choice.action === 'create'
      ? preview.title === choice.title &&
        preview.members.length === choice.member_ids.length &&
        preview.members.every((member, index) => member.id === choice.member_ids[index])
      : preview.incident_id === choice.incident_id && preview.note === choice.note)
  )
}
function next(value: unknown, start: number, maximum: number) {
  if (value === -1) return -1
  const result = integer(value, 0, maximum)
  if (result !== start + 20) throw refused()
  return result
}
export function incidentsPage(value: unknown, start: number): IncidentsPage {
  const row = object(value)
  return {
    incidents: unique(array(row.incidents, summary, 20)),
    next_start: next(row.next_start, start, 100),
    checked_at: time(row.checked_at),
  }
}
export function incidentOpenings(value: unknown, start: number): IncidentOpenings {
  const row = object(value)
  const result = unique(array(row.members, member, 20))
  if (typeof row.limited !== 'boolean' || result.some((member) => !member.verified_opening))
    throw refused()
  return {
    members: result,
    limited: row.limited,
    next_start: next(row.next_start, start, 2200),
    checked_at: time(row.checked_at),
  }
}
export function incidentDetail(value: unknown, identifier: string, start: number): IncidentDetail {
  const row = object(value)
  const incident = summary(row.incident),
    current = members(row.members)
  const events = unique(array(row.events, incidentRecord, 20))
  if (
    incident.id !== identifier ||
    current.length !== incident.member_count ||
    events.some(
      (event, index) =>
        event.incident_id !== identifier ||
        event.revision !== incident.revision - start - index ||
        event.title !== incident.title ||
        event.members.length !== current.length ||
        event.members.some((member, position) => member.id !== current[position].id),
    )
  )
    throw refused()
  return {
    incident,
    members: current,
    events,
    next_start: next(row.next_start, start, 100),
    checked_at: time(row.checked_at),
  }
}
