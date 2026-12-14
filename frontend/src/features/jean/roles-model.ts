import type { ConsoleRole, ListedRole } from '../../api/roles.ts'

export const ROLE_WORDS: Record<ConsoleRole, string> = {
  operator: 'Can make changes',
  viewer: 'View only',
}

/** Add or change one person; names are matched exactly as Portal spells them. */
export function withPerson(list: ListedRole[], username: string, role: ConsoleRole): ListedRole[] {
  const name = username.trim()
  if (!name) return list
  const others = list.filter((entry) => entry.username !== name)
  return [...others, { username: name, role }].sort((a, b) => a.username.localeCompare(b.username))
}

export function withoutPerson(list: ListedRole[], username: string): ListedRole[] {
  return list.filter((entry) => entry.username !== username)
}
