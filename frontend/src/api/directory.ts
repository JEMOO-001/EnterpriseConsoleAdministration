import type {
  GroupDetail,
  GroupMembersPage,
  GroupsPage,
  RolesPage,
  UserDetail,
  UsersPage,
} from './directory-types'
import { readPortal } from './session-read.ts'

function pageParams(params: URLSearchParams, names = ['q', 'start']) {
  const page = new URLSearchParams()
  for (const name of names) {
    const value = params.get(name)
    if (value) page.set(name, value)
  }
  page.set('num', '20')
  return page
}

export const directoryApi = {
  users: (params: URLSearchParams, signal: AbortSignal) =>
    readPortal<UsersPage>(
      `/api/users?${pageParams(params, ['q', 'start', 'sort', 'order'])}`,
      signal,
    ),
  user: (username: string, signal: AbortSignal) =>
    readPortal<UserDetail>(`/api/users/detail?${new URLSearchParams({ username })}`, signal),
  groups: (params: URLSearchParams, signal: AbortSignal) =>
    readPortal<GroupsPage>(
      `/api/groups?${pageParams(params, ['q', 'start', 'sort', 'order', 'mine'])}`,
      signal,
    ),
  group: (id: string, signal: AbortSignal) => readPortal<GroupDetail>(`/api/groups/${id}`, signal),
  members: (id: string, params: URLSearchParams, signal: AbortSignal) =>
    readPortal<GroupMembersPage>(`/api/groups/${id}/members?${pageParams(params)}`, signal),
  roles: (params: URLSearchParams, signal: AbortSignal) =>
    readPortal<RolesPage>(`/api/roles?${pageParams(params)}`, signal),
}

export const userDetailUrl = (username: string) =>
  `/users/detail?${new URLSearchParams({ username })}`
