import type { PortalUser } from '../../api/directory-types'
import { accountStatus, reportedDate } from './format'

export function UserAccountDetails({ user }: { user: PortalUser }) {
  const facts = [
    ['Username', user.username],
    ['Full name', user.full_name ?? 'Not reported'],
    ['Portal role', user.role ?? 'Not reported'],
    ['Custom role ID', user.role_id ?? 'Not reported'],
    ['Organization ID', user.org_id ?? 'Not reported'],
    ['Identity provider', user.provider ?? 'Not reported'],
    ['Account status', accountStatus(user.disabled)],
    ['Profile visibility', user.access],
    ['Created', reportedDate(user.created_ms)],
    ['Last login reported', reportedDate(user.last_login_ms)],
  ]
  return (
    <section className="directory-detail" aria-label="Account details">
      <h2>{user.full_name || user.username}</h2>
      <dl className="directory-facts">
        {facts.map(([label, value]) => (
          <div key={label}>
            <dt>{label}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
    </section>
  )
}
