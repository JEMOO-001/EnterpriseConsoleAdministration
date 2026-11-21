import { Link } from 'react-router-dom'
import type { PortalItem } from '../../api/content-types'
import { sharingRecheckReasons, type SharingApplyView } from '../../api/group-sharing'
import { relativeTime } from './easy-builders'
import { CopyId, StatusPill } from './easy-kit'

function describeOutcome(outcome: SharingApplyView) {
  if (outcome.native_receipt === 'refused') {
    return {
      status: 'broken' as const,
      label: 'Portal refused the change',
      detail:
        'Portal returned a refusal for the selected group. Review the saved request before starting a new change.',
    }
  }
  if (outcome.native_receipt === 'unknown') {
    return {
      status: 'unknown' as const,
      label: 'Outcome unknown',
      detail:
        'The Console could not confirm Portal’s receipt. Inspect the saved request before taking another action.',
    }
  }
  if (outcome.recheck === 'verified') {
    return {
      status: 'ok' as const,
      label: 'Verified in Portal',
      detail:
        'Portal accepted the request and the observed group list matches the requested change.',
    }
  }
  return {
    status: 'check' as const,
    label: 'Accepted, recheck unverified',
    detail: outcome.recheck_reason
      ? sharingRecheckReasons[outcome.recheck_reason]
      : 'Portal accepted the request. Its current sharing could not be confirmed.',
  }
}

export function SharingOutcome({
  outcome,
  item,
  working,
  recovering,
  recover,
}: {
  outcome: SharingApplyView
  item: PortalItem
  working: boolean
  recovering: boolean
  recover: () => Promise<void>
}) {
  const verdict = describeOutcome(outcome)
  const record = outcome.request
  const canRecover =
    record.operation === 'share' &&
    record.state === 'receipt_observed' &&
    record.native_receipt === 'accepted'
  return (
    <section
      className={verdict.status === 'ok' ? 'easy-card easy-verified' : 'easy-card'}
      aria-label="Verification"
    >
      <StatusPill status={verdict.status} label={verdict.label} />
      <h2>Sharing result</h2>
      <p>{verdict.detail}</p>
      <p>
        {record.operation === 'share' ? 'Shared' : 'Unshared'} {item.title} with{' '}
        {record.group_title || 'this group'} — before: {record.before_groups.length}{' '}
        {record.before_groups.length === 1 ? 'group' : 'groups'}; after:{' '}
        {record.requested_groups.length} {record.requested_groups.length === 1 ? 'group' : 'groups'}
        {outcome.recheck_checked_at ? ` · checked ${relativeTime(outcome.recheck_checked_at)}` : ''}
        .
      </p>
      <p className="easy-muted">
        Request ID <CopyId id={record.id} full />
      </p>
      <div className="easy-verified-actions">
        <Link className="easy-button easy-button-secondary" to={`/items/${item.id}`}>
          Open item
        </Link>
        {canRecover ? (
          <button
            type="button"
            className="easy-button easy-button-secondary"
            disabled={working}
            onClick={() => void recover()}
          >
            {recovering ? 'Preparing recovery…' : 'Undo this share (preview first)'}
          </button>
        ) : null}
      </div>
    </section>
  )
}
