import type { UseQueryResult } from '@tanstack/react-query'
import type { SharingApproval, SharingApprovalsPage } from '../../api/group-sharing'
import { RequestState } from '../../components/RequestState'
import { CopyId } from './easy-kit'

export function SharingApprovals({
  approvals,
  working,
  revokeBusy,
  revokeApproval,
}: {
  approvals: UseQueryResult<SharingApprovalsPage>
  working: boolean
  revokeBusy: string | null
  revokeApproval: (approval: SharingApproval) => Promise<void>
}) {
  return (
    <section className="easy-card" aria-label="Approved sharing">
      <div className="easy-card-head">
        <h2>Approved sharing — in the Console, no .env edit</h2>
      </div>
      <p className="easy-muted">
        Each approval covers one item, one group, one operation, and you. Approving is what lets a
        preview be saved; revoking blocks further previews and applies for that change at once.
        Revoking never changes anything in Portal itself.
      </p>
      <RequestState
        loading={approvals.isPending}
        error={approvals.error}
        hasData={Boolean(approvals.data)}
        onRetry={() => void approvals.refetch()}
      />
      {(approvals.data?.approvals ?? []).length === 0 && approvals.data ? (
        <p className="easy-muted">
          No approvals recorded yet. Tick the approval box in Step 3 above, or approve when sharing
          with dependencies below.
        </p>
      ) : null}
      <ul className="easy-dep-tree">
        {(approvals.data?.approvals ?? []).map((approval) => (
          <li key={approval.id} className="easy-dep-row">
            <div>
              <strong>
                {approval.item_title ?? 'Item'} — {approval.operation}
              </strong>
              <span className="easy-muted">
                {approval.group_title ?? 'Group'} · by {approval.username} ·{' '}
                {new Date(approval.created_at).toLocaleString()}
                {approval.revoked
                  ? ` · revoked ${approval.revoked_at ? new Date(approval.revoked_at).toLocaleString() : ''}`
                  : ''}
              </span>
              {approval.item_title ? <CopyId id={approval.item_id} /> : null}
              {!approval.revoked ? (
                <button
                  type="button"
                  className="easy-button easy-button-secondary"
                  disabled={working || revokeBusy !== null}
                  onClick={() => void revokeApproval(approval)}
                >
                  {revokeBusy === approval.id ? 'Revoking…' : 'Revoke'}
                </button>
              ) : null}
            </div>
          </li>
        ))}
      </ul>
    </section>
  )
}
