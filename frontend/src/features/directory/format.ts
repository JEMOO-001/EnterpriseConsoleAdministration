import type { MembershipType } from '../../api/directory-types'

export function reportedDate(value: number | null) {
  return value !== null && value >= 0 && value <= 8_640_000_000_000_000
    ? new Date(value).toLocaleString()
    : 'Not reported'
}

export function membershipLabel(value: MembershipType) {
  const labels = {
    owner: 'Owner',
    admin: 'Group manager',
    member: 'Member',
    none: 'Not a member',
    unknown: 'Not reported',
  }
  return labels[value]
}

export function accountStatus(disabled: boolean | null) {
  return disabled === null ? 'Not reported' : disabled ? 'Disabled' : 'Enabled'
}
