import { useSearchParams } from 'react-router-dom'
import { RefreshCw } from 'lucide-react'
import { directoryApi } from '../../api/directory'
import { RequestState } from '../../components/RequestState'
import { DirectoryScope } from './DirectoryScope'
import { DirectoryPagination } from './DirectoryPagination'
import { PrivilegeList } from './PrivilegeList'
import { useDirectoryQuery } from './useDirectoryQuery'

export function RolesPage() {
  const [params, setParams] = useSearchParams()
  const query = useDirectoryQuery('roles', [params.toString()], (signal) =>
    directoryApi.roles(params, signal),
  )
  return (
    <>
      <div className="section-heading directory-heading">
        <h2>Portal custom roles</h2>
        <button
          className="button button-secondary"
          disabled={query.isFetching}
          onClick={() => void query.refetch()}
        >
          <RefreshCw size={16} />
          Refresh roles
        </button>
      </div>
      <RequestState loading={query.isPending} error={query.error} hasData={Boolean(query.data)} />
      {query.data ? (
        <>
          <DirectoryScope evidence={query.data}>
            This catalog contains the custom roles Portal returned, including any reported pre-built
            custom roles. It is not a complete list of built-in roles or effective user privileges.
          </DirectoryScope>
          {!query.data.roles.length ? (
            <div className="empty-state">
              <h2>No custom roles were returned</h2>
              <p>
                Built-in role codes can still appear on user profiles. Portal controls which catalog
                entries this account can see.
              </p>
            </div>
          ) : (
            <ul className="directory-role-list">
              {query.data.roles.map((role) => (
                <li key={role.id}>
                  <h3>{role.name}</h3>
                  <p className="muted">
                    Role ID: <code>{role.id}</code>
                  </p>
                  {role.description ? (
                    <p className="directory-message">{role.description}</p>
                  ) : null}
                  <PrivilegeList
                    privileges={role.privileges}
                    truncated={role.privileges_truncated}
                  />
                </li>
              ))}
            </ul>
          )}
          <DirectoryPagination
            page={query.data}
            count={query.data.roles.length}
            busy={query.isFetching}
            label="Custom role pages"
            onMove={(start) => setParams({ start: String(start) })}
          />
        </>
      ) : null}
    </>
  )
}
