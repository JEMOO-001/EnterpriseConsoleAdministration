import type { Sharing } from './content-types'
import { readPortal } from './session-read.ts'

export interface ItemSharingReport {
  item_id: string
  title: string | null
  sharing: Sharing
  groups: { id: string; title: string }[]
  group_evidence: 'observed' | 'unavailable'
  groups_truncated: boolean
  sharing_complete: false
  effective_access_tested: false
  scope: string
  checked_at: string
  limitations: string[]
}

const idPattern = /^[a-f0-9]{32}$/
const refuse = (): never => {
  throw new Error('The item group sharing report could not be verified.')
}
function record(value: unknown): Record<string, unknown> {
  return value && typeof value === 'object' && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : refuse()
}
function text(value: unknown, limit: number): string {
  return typeof value === 'string' && value.trim().length > 0 && value.length <= limit
    ? value
    : refuse()
}
// The backend's group-title rule: Unicode scalar values only, Python str.strip() must leave text
// and at most 1024 code points remain. JavaScript trim() differs (it strips U+FEFF, keeps U+001C-U+001F and U+0085).
const pythonWhitespace = new Set([
  0x09, 0x0a, 0x0b, 0x0c, 0x0d, 0x1c, 0x1d, 0x1e, 0x1f, 0x20, 0x85, 0xa0, 0x1680, 0x2000, 0x2001,
  0x2002, 0x2003, 0x2004, 0x2005, 0x2006, 0x2007, 0x2008, 0x2009, 0x200a, 0x2028, 0x2029, 0x202f,
  0x205f, 0x3000,
])
function groupTitle(value: unknown): string {
  if (typeof value !== 'string' || value.length > 2048) return refuse()
  let points = 0
  let visible = false
  for (const char of value) {
    const point = char.codePointAt(0) as number
    // A lone surrogate is not a Unicode scalar value; the backend refuses it as malformed.
    if (point >= 0xd800 && point <= 0xdfff) return refuse()
    points++
    visible ||= !pythonWhitespace.has(point)
  }
  return visible && points <= 1024 ? value : refuse()
}
function checkedAt(value: unknown): string {
  const stamp = text(value, 40)
  if (!/^(?!0000)\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|\+00:00)$/.test(stamp))
    return refuse()
  const date = new Date(stamp)
  if (!Number.isFinite(date.getTime()) || date.toISOString().slice(0, 19) !== stamp.slice(0, 19))
    return refuse()
  return stamp
}

export function itemSharingReport(value: unknown, expectedId: string): ItemSharingReport {
  const data = record(value)
  if (
    !idPattern.test(expectedId) ||
    data.item_id !== expectedId ||
    typeof data.sharing !== 'string' ||
    !['public', 'org', 'shared', 'private', 'unknown'].includes(data.sharing) ||
    typeof data.group_evidence !== 'string' ||
    !['observed', 'unavailable'].includes(data.group_evidence) ||
    !Array.isArray(data.groups) ||
    data.groups.length > 100 ||
    typeof data.groups_truncated !== 'boolean' ||
    data.sharing_complete !== false ||
    data.effective_access_tested !== false ||
    !Array.isArray(data.limitations) ||
    data.limitations.length < 1 ||
    data.limitations.length > 8
  )
    return refuse()
  const seen = new Set<string>()
  const groups = data.groups.map((value) => {
    const group = record(value)
    const id = text(group.id, 32)
    if (!idPattern.test(id) || seen.has(id)) return refuse()
    seen.add(id)
    return { id, title: groupTitle(group.title) }
  })
  if (
    (data.group_evidence === 'unavailable' && (groups.length > 0 || data.groups_truncated)) ||
    (data.groups_truncated && groups.length !== 100)
  )
    return refuse()
  return {
    item_id: expectedId,
    title:
      data.title === null || data.title === undefined
        ? null
        : typeof data.title === 'string' && data.title.length > 0 && data.title.length <= 2048
          ? data.title
          : refuse(),
    sharing: data.sharing as Sharing,
    groups,
    group_evidence: data.group_evidence as ItemSharingReport['group_evidence'],
    groups_truncated: data.groups_truncated,
    sharing_complete: false,
    effective_access_tested: false,
    scope: text(data.scope, 512),
    checked_at: checkedAt(data.checked_at),
    limitations: data.limitations.map((value) => text(value, 1024)),
  }
}

export const itemSharingApi = {
  async read(id: string, signal: AbortSignal): Promise<ItemSharingReport> {
    if (typeof id !== 'string' || !/^[a-fA-F0-9]{32}$/.test(id)) return refuse()
    const normalized = id.toLowerCase()
    const data = await readPortal<unknown>(`/api/content/${normalized}/sharing`, signal)
    return itemSharingReport(data, normalized)
  },
}
