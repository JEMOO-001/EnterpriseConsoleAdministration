import type { ActivityEvent } from '../../api/activity.ts'

const WORDS: Record<string, string> = {
  create_user: 'Created a person',
  import_users: 'Imported people',
  change_role: 'Changed a role',
  add_to_group: 'Added to a group',
  reset_password: 'Reset a password',
  disable: 'Disabled an account',
  enable: 'Enabled an account',
  delete_user: 'Deleted an account',
  change_type: 'Changed a user type',
  group_create: 'Created a group',
  group_update: 'Updated a group',
  group_remove: 'Removed people from a group',
  group_member_type: 'Changed a group member',
  group_owner: 'Changed a group owner',
  group_delete: 'Deleted a group',
  role_create: 'Created a role',
  role_update: 'Updated a role',
  role_delete: 'Deleted a role',
  people_writes_on: 'Switched changes to people on',
  people_writes_off: 'Switched changes to people off',
}

/** A short sentence for one recorded action; an unknown code is shown as plain words, never hidden. */
export function describeAction(action: string): string {
  return WORDS[action] ?? action.replace(/_/g, ' ')
}

export type OutcomeView = { label: string; tone: 'ok' | 'warn' | 'bad' }

export function describeOutcome(outcome: ActivityEvent['outcome']): OutcomeView {
  if (outcome === 'done') return { label: 'Done', tone: 'ok' }
  if (outcome === 'partial') return { label: 'Partly done', tone: 'warn' }
  return { label: 'Failed', tone: 'bad' }
}
