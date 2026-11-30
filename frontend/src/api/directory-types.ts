export type ProfileAccess = 'private' | 'org' | 'public' | 'unknown'
export type MembershipType = 'owner' | 'admin' | 'member' | 'none' | 'unknown'

export interface PortalUser {
  username: string
  full_name: string | null
  role: string | null
  role_id: string | null
  access: ProfileAccess
  provider: string | null
  disabled: boolean | null
  last_login_ms: number | null
  created_ms: number | null
  org_id: string | null
  user_type?: string | null
}

export interface PortalGroup {
  id: string
  title: string
  owner: string
  access: ProfileAccess
  snippet: string | null
  org_id: string | null
  created_ms: number | null
  modified_ms: number | null
  is_invitation_only: boolean | null
  is_view_only: boolean | null
  // Reported member count when Portal supplied it; null means unknown, never zero.
  member_count: number | null
  // The signed-in user's membership, when the listing knows it (the "mine"
  // listing); null means the listing did not establish it.
  member_type: MembershipType | null
}

export interface DirectoryEvidence {
  scope: string
  checked_at: string
}

export interface DirectoryPage extends DirectoryEvidence {
  total: number
  next_start: number
  start: number
}

export interface UsersPage extends DirectoryPage {
  users: PortalUser[]
}

export interface UserMembership {
  group: PortalGroup
  member_type: MembershipType
}

export interface UserDetail extends DirectoryEvidence {
  user: PortalUser
  groups: UserMembership[] | null
  groups_truncated: boolean
  privileges: string[] | null
  privileges_truncated: boolean
  notes: string[]
}

export interface GroupsPage extends DirectoryPage {
  groups: PortalGroup[]
}

export interface GroupDetail extends DirectoryEvidence {
  group: PortalGroup
  notes: string[]
}

export interface GroupOwner {
  username: string
  full_name: string | null
}

export interface GroupMember extends GroupOwner {
  member_type: 'admin' | 'member' | 'unknown'
  joined_ms: number | null
}

export interface GroupMembersPage extends DirectoryPage {
  members: GroupMember[]
  owner: GroupOwner | null
}

export interface PortalRole {
  id: string
  name: string
  description: string | null
  privileges: string[] | null
  privileges_truncated: boolean
  created_ms: number | null
  modified_ms: number | null
}

export interface RolesPage extends DirectoryPage {
  roles: PortalRole[]
}
