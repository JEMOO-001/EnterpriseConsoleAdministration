import { consoleResult, readPortal } from './session-read.ts'

export interface SharingDependency {
  key: string
  kind: 'item' | 'url'
  state: 'observed' | 'unavailable' | 'unverified'
  depth: number
  sharing: 'private' | 'org' | 'public' | 'shared' | 'unknown' | null
}

export interface SharingRequestView {
  id: string
  preview_id: string
  operation: 'share' | 'unshare'
  state: 'preview' | 'unknown' | 'receipt_observed'
  item_id: string
  item_title: string
  item_type:
    | 'Web Map'
    | 'Web Mapping Application'
    | 'Feature Service'
    | 'Map Service'
    | 'Image Service'
    | 'Vector Tile Service'
  group_id: string
  group_title: string
  group_owner: string
  group_access: 'private' | 'org' | 'public'
  username: string
  membership: 'reported_member' | 'not_reported' | 'unavailable'
  memberships_truncated: boolean
  // Admin context, when the backend reports it: the preview was prepared
  // under an administrator override (e.g. sharing an item owned by another
  // user). Absent on records from before the backend reports it, and never
  // decided by the frontend — the backend is the authority.
  is_admin: boolean
  admin_note: string | null
  before_groups: string[]
  requested_groups: string[]
  dependencies: SharingDependency[]
  dependency_edges: number
  dependencies_truncated: boolean
  created_at: string
  expires_at: string
  claimed_at: string | null
  intent_at: string | null
  completed_at: string | null
  native_receipt: 'accepted' | 'refused' | 'unknown' | null
  confirmation_consumed: boolean
  apply_available: boolean
  consent_restored: false
  sharing_state_verified: false
  effective_access_tested: false
  limitations: string[]
}

export const sharingRecheckReasons = {
  read_failed: 'The Console could not read the item after Portal replied.',
  groups_unavailable: 'Portal did not provide usable group-sharing evidence.',
  groups_truncated:
    'Portal returned a partial group list, so the selected group’s absence could not be confirmed.',
  state_mismatch: 'The observed group list does not match the requested change.',
} as const

export type SharingRecheckReason = keyof typeof sharingRecheckReasons

export interface SharingApplyView {
  request: SharingRequestView
  native_receipt: 'accepted' | 'refused' | 'unknown'
  recheck: 'verified' | 'unverified' | 'not_attempted'
  recheck_checked_at: string | null
  recheck_reason?: SharingRecheckReason | null
  limitations: string[]
}

const idPattern = /^[a-f0-9]{32}$/
const refuse = (): never => {
  throw new Error('The saved group sharing record could not be verified.')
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
function optionalCheckedAt(value: unknown): string | null {
  return value === null ? null : checkedAt(value)
}
// The backend's username rule: trimmed, 1-128 characters, printable, no path/query/fragment
// characters, never a dot segment, so the name stays one encoded path segment.
export function validUsername(value: string): boolean {
  const username = value.trim()
  if (
    username.length < 1 ||
    username.length > 128 ||
    username === '.' ||
    username === '..' ||
    [...username].some(
      (char) =>
        '/?#%'.includes(char) || char.codePointAt(0)! < 0x20 || char.codePointAt(0) === 0x7f,
    )
  )
    return false
  return true
}
export function validIdentifier(value: string): boolean {
  return typeof value === 'string' && /^[a-fA-F0-9]{32}$/.test(value)
}
function identifier(value: unknown): string {
  const id = text(value, 32)
  if (!idPattern.test(id)) return refuse()
  return id
}
function optionalIdentifierList(value: unknown): string[] {
  // The backend records before_groups on the preview/apply record, but it is
  // optional: an older record (or a private item) carries no list, which
  // means no groups before the change.
  if (value === undefined || value === null) return []
  return identifierList(value)
}
function optionalAdminNote(value: unknown): string | null {
  if (value === undefined || value === null) return null
  return text(value, 1024)
}
function optionalIsAdmin(value: unknown): boolean {
  if (value === undefined || value === null) return false
  if (typeof value !== 'boolean') return refuse()
  return value
}
function identifierList(value: unknown): string[] {
  if (!Array.isArray(value)) return refuse()
  const seen = new Set<string>()
  return value.map((entry) => {
    const id = identifier(entry)
    if (seen.has(id)) return refuse()
    seen.add(id)
    return id
  })
}
function dependency(value: unknown): SharingDependency {
  const data = record(value)
  const key = text(data.key, 64)
  if (
    (data.kind !== 'item' && data.kind !== 'url') ||
    (data.kind === 'item' && !/^[a-f0-9]{32}$/.test(key)) ||
    (data.kind === 'url' && !/^[a-f0-9]{64}$/.test(key)) ||
    !['observed', 'unavailable', 'unverified'].includes(data.state as string) ||
    typeof data.depth !== 'number' ||
    !Number.isInteger(data.depth) ||
    data.depth < 1 ||
    data.depth > 3 ||
    !(
      data.sharing === null ||
      ['private', 'org', 'public', 'shared', 'unknown'].includes(data.sharing as string)
    )
  )
    return refuse()
  return {
    key,
    kind: data.kind as SharingDependency['kind'],
    state: data.state as SharingDependency['state'],
    depth: data.depth,
    sharing: data.sharing as SharingDependency['sharing'],
  }
}

export function sharingRequestView(value: unknown, expectedItemId?: string): SharingRequestView {
  const data = record(value)
  const expected = expectedItemId ? expectedItemId.toLowerCase() : undefined
  if (
    (expected && !idPattern.test(expected)) ||
    !idPattern.test(identifier(data.id)) ||
    !idPattern.test(identifier(data.preview_id)) ||
    (data.operation !== 'share' && data.operation !== 'unshare') ||
    !['preview', 'unknown', 'receipt_observed'].includes(data.state as string) ||
    (expected && data.item_id !== expected) ||
    ![
      'Web Map',
      'Web Mapping Application',
      'Feature Service',
      'Map Service',
      'Image Service',
      'Vector Tile Service',
    ].includes(data.item_type as string) ||
    !['private', 'org', 'public'].includes(data.group_access as string) ||
    !['reported_member', 'not_reported', 'unavailable'].includes(data.membership as string) ||
    typeof data.memberships_truncated !== 'boolean' ||
    !Array.isArray(data.dependencies) ||
    data.dependencies.length > 24 ||
    typeof data.dependency_edges !== 'number' ||
    !Number.isInteger(data.dependency_edges) ||
    data.dependency_edges < 0 ||
    data.dependency_edges > 80 ||
    typeof data.dependencies_truncated !== 'boolean' ||
    typeof data.confirmation_consumed !== 'boolean' ||
    typeof data.apply_available !== 'boolean' ||
    data.consent_restored !== false ||
    data.sharing_state_verified !== false ||
    data.effective_access_tested !== false ||
    !Array.isArray(data.limitations) ||
    data.limitations.length < 1 ||
    data.limitations.length > 8 ||
    (data.native_receipt !== null &&
      !['accepted', 'refused', 'unknown'].includes(data.native_receipt as string))
  )
    return refuse()
  return {
    id: identifier(data.id),
    preview_id: identifier(data.preview_id),
    operation: data.operation as SharingRequestView['operation'],
    state: data.state as SharingRequestView['state'],
    item_id: identifier(data.item_id),
    item_title: text(data.item_title, 1024),
    item_type: data.item_type as SharingRequestView['item_type'],
    group_id: identifier(data.group_id),
    group_title: groupTitle(data.group_title),
    group_owner: text(data.group_owner, 128),
    group_access: data.group_access as SharingRequestView['group_access'],
    username: text(data.username, 128),
    membership: data.membership as SharingRequestView['membership'],
    memberships_truncated: data.memberships_truncated,
    is_admin: optionalIsAdmin(data.is_admin),
    admin_note: optionalAdminNote(data.admin_note),
    before_groups: optionalIdentifierList(data.before_groups),
    requested_groups: identifierList(data.requested_groups),
    dependencies: data.dependencies.map(dependency),
    dependency_edges: data.dependency_edges,
    dependencies_truncated: data.dependencies_truncated,
    created_at: checkedAt(data.created_at),
    expires_at: checkedAt(data.expires_at),
    claimed_at: optionalCheckedAt(data.claimed_at),
    intent_at: optionalCheckedAt(data.intent_at),
    completed_at: optionalCheckedAt(data.completed_at),
    native_receipt: data.native_receipt as SharingRequestView['native_receipt'],
    confirmation_consumed: data.confirmation_consumed,
    apply_available: data.apply_available,
    consent_restored: false,
    sharing_state_verified: false,
    effective_access_tested: false,
    limitations: data.limitations.map((entry) => text(entry, 1024)),
  }
}

export function sharingApplyView(value: unknown): SharingApplyView {
  const data = record(value)
  if (
    !['accepted', 'refused', 'unknown'].includes(data.native_receipt as string) ||
    !['verified', 'unverified', 'not_attempted'].includes(data.recheck as string) ||
    !Array.isArray(data.limitations) ||
    data.limitations.length < 1 ||
    data.limitations.length > 8
  )
    return refuse()
  const reason = data.recheck_reason
  if (
    reason !== undefined &&
    reason !== null &&
    (data.recheck !== 'unverified' ||
      typeof reason !== 'string' ||
      !Object.hasOwn(sharingRecheckReasons, reason))
  ) {
    return refuse()
  }
  return {
    request: sharingRequestView(data.request),
    native_receipt: data.native_receipt as SharingApplyView['native_receipt'],
    recheck: data.recheck as SharingApplyView['recheck'],
    recheck_checked_at: optionalCheckedAt(data.recheck_checked_at),
    ...(reason !== undefined ? { recheck_reason: reason as SharingRecheckReason | null } : {}),
    limitations: data.limitations.map((entry) => text(entry, 1024)),
  }
}

export interface SharingApproval {
  id: string
  item_id: string
  group_id: string
  operation: 'share' | 'unshare'
  username: string
  item_title: string | null
  group_title: string | null
  preview_id: string | null
  request_id: string | null
  created_at: string
  revoked_at: string | null
  revoked: boolean
}

export interface SharingApprovalsPage {
  approvals: SharingApproval[]
  limited: boolean
}

function optionalIdentifier(value: unknown): string | null {
  return value === null ? null : identifier(value)
}

function optionalTitle(value: unknown): string | null {
  if (value === null) return null
  return text(value, 256)
}

export function sharingApproval(value: unknown): SharingApproval {
  const data = record(value)
  if (
    !idPattern.test(identifier(data.id)) ||
    (data.operation !== 'share' && data.operation !== 'unshare') ||
    typeof data.username !== 'string' ||
    typeof data.revoked !== 'boolean' ||
    (data.revoked_at !== null && typeof data.revoked_at !== 'string')
  )
    return refuse()
  return {
    id: identifier(data.id),
    item_id: identifier(data.item_id),
    group_id: identifier(data.group_id),
    operation: data.operation as SharingApproval['operation'],
    username: text(data.username, 128),
    item_title: optionalTitle(data.item_title),
    group_title: optionalTitle(data.group_title),
    preview_id: optionalIdentifier(data.preview_id),
    request_id: optionalIdentifier(data.request_id),
    created_at: checkedAt(data.created_at),
    revoked_at: optionalCheckedAt(data.revoked_at),
    revoked: data.revoked,
  }
}

export function sharingApprovalsPage(value: unknown): SharingApprovalsPage {
  const data = record(value)
  if (
    !Array.isArray(data.approvals) ||
    data.approvals.length > 100 ||
    typeof data.limited !== 'boolean'
  )
    return refuse()
  return {
    approvals: data.approvals.map(sharingApproval),
    limited: data.limited,
  }
}

async function mutate<T>(
  path: string,
  csrfToken: string,
  body: unknown,
  validate: (value: unknown) => T,
): Promise<T> {
  if (typeof csrfToken !== 'string' || csrfToken.length === 0) return refuse()
  const response = await fetch(path, {
    method: 'POST',
    credentials: 'same-origin',
    headers: {
      Accept: 'application/json',
      ...(body === undefined ? {} : { 'Content-Type': 'application/json' }),
      'X-CSRF-Token': csrfToken,
    },
    ...(body === undefined ? {} : { body: JSON.stringify(body) }),
  })
  return validate(await consoleResult<unknown>(response))
}

export const groupSharingApi = {
  async preview(
    itemId: string,
    groupId: string,
    username: string,
    csrfToken: string,
    operation: 'share' | 'unshare' = 'share',
  ): Promise<SharingRequestView> {
    if (!validIdentifier(itemId) || !validIdentifier(groupId) || !validUsername(username))
      return refuse()
    return mutate(
      '/api/group-sharing/previews',
      csrfToken,
      {
        item_id: itemId.toLowerCase(),
        group_id: groupId.toLowerCase(),
        username: username.trim(),
        operation,
      },
      (value) => sharingRequestView(value, itemId),
    )
  },
  async apply(identifier: string, csrfToken: string): Promise<SharingApplyView> {
    if (!validIdentifier(identifier)) return refuse()
    return mutate(
      `/api/group-sharing/requests/${identifier.toLowerCase()}/apply`,
      csrfToken,
      { confirmed: true },
      sharingApplyView,
    )
  },
  async recovery(identifier: string, csrfToken: string): Promise<SharingRequestView> {
    if (!validIdentifier(identifier)) return refuse()
    // The recovery endpoint rejects any non-empty body, so no body is sent at all.
    return mutate(
      `/api/group-sharing/requests/${identifier.toLowerCase()}/recovery`,
      csrfToken,
      undefined,
      (value) => sharingRequestView(value),
    )
  },
  async status(identifier: string, signal: AbortSignal): Promise<SharingRequestView> {
    if (!validIdentifier(identifier)) return refuse()
    const data = await readPortal<unknown>(
      `/api/group-sharing/requests/${identifier.toLowerCase()}`,
      signal,
    )
    return sharingRequestView(data)
  },
  /**
   * Record one exact in-Console approval: the signed-in operator approves one
   * item, group, and operation. The approval is the in-Console equivalent of
   * one .env grant line — it lets the grant check pass for that tuple, and
   * never authorizes a change by itself.
   */
  async recordApproval(
    itemId: string,
    groupId: string,
    username: string,
    operation: 'share' | 'unshare',
    csrfToken: string,
    itemTitle?: string,
    groupTitle?: string,
  ): Promise<SharingApproval> {
    if (!validIdentifier(itemId) || !validIdentifier(groupId) || !validUsername(username))
      return refuse()
    return mutate(
      '/api/group-sharing/approvals',
      csrfToken,
      {
        item_id: itemId.toLowerCase(),
        group_id: groupId.toLowerCase(),
        username: username.trim(),
        operation,
        ...(itemTitle ? { item_title: itemTitle } : {}),
        ...(groupTitle ? { group_title: groupTitle } : {}),
      },
      sharingApproval,
    )
  },
  /**
   * Record the share AND unshare approvals for one item and group, as two
   * separate per-operation records. A governed preview has always required
   * both legs (the unshare leg is the recovery capacity for the share), and
   * the .env workflow always wrote the pair. Each leg can be revoked on its own.
   */
  async recordApprovalPair(
    itemId: string,
    groupId: string,
    username: string,
    csrfToken: string,
    itemTitle?: string,
    groupTitle?: string,
  ): Promise<[SharingApproval, SharingApproval]> {
    const share = await this.recordApproval(
      itemId,
      groupId,
      username,
      'share',
      csrfToken,
      itemTitle,
      groupTitle,
    )
    const unshare = await this.recordApproval(
      itemId,
      groupId,
      username,
      'unshare',
      csrfToken,
      itemTitle,
      groupTitle,
    )
    return [share, unshare]
  },
  async listApprovals(signal: AbortSignal): Promise<SharingApprovalsPage> {
    const data = await readPortal<unknown>('/api/group-sharing/approvals', signal)
    return sharingApprovalsPage(data)
  },
  /**
   * Revoke one approval: further previews/applies for its tuple are refused at
   * once. Revoking never touches Portal sharing state.
   */
  async revokeApproval(identifier: string, csrfToken: string): Promise<SharingApproval> {
    if (!validIdentifier(identifier)) return refuse()
    return mutate(
      `/api/group-sharing/approvals/${identifier.toLowerCase()}/revoke`,
      csrfToken,
      undefined,
      sharingApproval,
    )
  },
}
