import { Link } from 'react-router-dom'
import type { UseQueryResult } from '@tanstack/react-query'
import type { PortalItem } from '../../api/content-types'
import type { PortalGroup } from '../../api/directory-types'
import type { DependencySharingPlan } from '../../api/group-sharing-dependencies'
import { RequestState } from '../../components/RequestState'
import {
  approvableTargets,
  dependencyPlanReasonText,
  groupSharingWords,
  planCounts,
  type DependencyShareResult,
} from './dependency-sharing'
import { CopyId, StatusPill, TypeBadge } from './easy-kit'

export function SharingDependencies({
  dependencyPlan,
  item,
  group,
  working,
  applying,
  withDependencies,
  toggleDependencies,
  batchConfirmed,
  setBatchConfirmed,
  batchResults,
  applyWithDependencies,
}: {
  dependencyPlan: UseQueryResult<DependencySharingPlan>
  item: PortalItem
  group: PortalGroup
  working: boolean
  applying: boolean
  withDependencies: boolean
  toggleDependencies: (value: boolean) => void
  batchConfirmed: boolean
  setBatchConfirmed: (value: boolean) => void
  batchResults: DependencyShareResult[] | null
  applyWithDependencies: () => Promise<void>
}) {
  const plan = dependencyPlan.data
  const targets = plan ? approvableTargets(plan) : []
  const counts = plan ? planCounts(plan) : null

  return (
    <section className="easy-card" aria-label="Share with dependencies">
      <div className="easy-card-head">
        <h2>Share with dependencies — so it actually works</h2>
      </div>
      <p className="easy-muted">
        Portal shares items one by one: sharing {item.title} does not share its layers, and sharing
        an app does not share its maps or layers. This list shows the dependencies observed by the
        Console and their reported sharing with {group.title}.
      </p>
      <RequestState
        loading={dependencyPlan.isPending}
        error={dependencyPlan.error}
        hasData={Boolean(dependencyPlan.data)}
        onRetry={() => void dependencyPlan.refetch()}
      />
      {dependencyPlan.data && !dependencyPlan.isError ? (
        <>
          <p className="easy-muted">
            {counts?.share ?? 0} to share · {counts?.none ?? 0} already work ·{' '}
            {counts?.blocked ?? 0} blocked
            {dependencyPlan.data.dependencies_truncated
              ? ' · Only the first 24 dependencies are shown.'
              : ''}
          </p>
          <ul className="easy-dep-tree">
            {[dependencyPlan.data.root, ...dependencyPlan.data.dependencies].map((entry) => (
              <li
                key={entry.key}
                className="easy-dep-row"
                style={{ paddingLeft: `${entry.depth * 16}px` }}
              >
                <div>
                  <span className="easy-item-name">
                    <strong>{entry.title ?? 'External service address'}</strong>
                    {entry.kind === 'item' ? <TypeBadge type={entry.item_type} /> : null}
                  </span>
                  <span className="easy-muted">
                    {entry.kind === 'url'
                      ? 'Service address'
                      : `${entry.item_type ?? 'Item'}${entry.depth === 0 ? ' · This item' : ''}`}
                  </span>
                  <StatusPill
                    status={
                      entry.group_sharing === 'shared'
                        ? 'ok'
                        : entry.group_sharing === 'not_shared'
                          ? 'check'
                          : 'unknown'
                    }
                    label={
                      entry.group_sharing === 'shared'
                        ? `●  ${groupSharingWords(entry.group_sharing)}`
                        : entry.group_sharing === 'not_shared'
                          ? `○  ${groupSharingWords(entry.group_sharing)}`
                          : `?  ${groupSharingWords(entry.group_sharing)}`
                    }
                  />
                  <p className="easy-muted">
                    {entry.plan === 'share'
                      ? `Will share with ${group.title}.`
                      : entry.plan === 'none'
                        ? dependencyPlanReasonText[entry.plan_reason ?? 'already_shared']
                        : `Blocked — ${entry.plan_reason ? dependencyPlanReasonText[entry.plan_reason] : entry.note}`}
                  </p>
                  {entry.plan_reason === 'not_owned' || entry.plan_reason === 'unsupported_type' ? (
                    <p className="easy-muted">{entry.note}</p>
                  ) : null}
                  {entry.item_id ? <CopyId id={entry.item_id} /> : null}
                </div>
              </li>
            ))}
          </ul>
          {targets.length > 0 ? (
            <>
              <label className="easy-confirm">
                <input
                  type="checkbox"
                  checked={withDependencies}
                  onChange={(event) => {
                    toggleDependencies(event.currentTarget.checked)
                  }}
                  disabled={working}
                />{' '}
                Share with dependencies — share {item.title} and the {targets.length} item
                {targets.length === 1 ? '' : 's'} above that still need it, in one go.
              </label>
              {withDependencies ? (
                <>
                  <div className="easy-before-after">
                    <p className="easy-before">
                      <strong>Before:</strong> none of these are shared with {group.title} yet.
                    </p>
                    <p className="easy-after">
                      <strong>After:</strong> {targets.map((target) => target.title).join(', ')}{' '}
                      shared with {group.title}.
                    </p>
                  </div>
                  <p className="easy-muted">
                    Confirming records one approval per item above (share and unshare for each) —
                    the root approval never covers a layer. Each item still gets its own preview,
                    apply, and recheck.
                  </p>
                  {counts && counts.blocked > 0 ? (
                    <p className="easy-muted">
                      {counts.blocked} blocked item{counts.blocked === 1 ? '' : 's'}{' '}
                      {counts.blocked === 1 ? 'is' : 'are'} not attempted — see the reasons above.
                    </p>
                  ) : null}
                  <ul className="easy-limitations">
                    {dependencyPlan.data.limitations.map((note) => (
                      <li key={note}>{note}</li>
                    ))}
                  </ul>
                  <form
                    onSubmit={(event) => {
                      event.preventDefault()
                      void applyWithDependencies()
                    }}
                  >
                    <label className="easy-confirm">
                      <input
                        type="checkbox"
                        checked={batchConfirmed}
                        onChange={(event) => setBatchConfirmed(event.currentTarget.checked)}
                        disabled={working}
                      />{' '}
                      I confirm each of these exact changes once. They cannot be repeated or undone
                      from here.
                    </label>
                    <button
                      type="submit"
                      className="easy-button easy-button-navy easy-confirm-button"
                      disabled={!batchConfirmed || working}
                    >
                      {applying
                        ? 'Sharing…'
                        : `Share ${targets.length} item${targets.length === 1 ? '' : 's'} with ${group.title}`}
                    </button>
                  </form>
                </>
              ) : null}
            </>
          ) : (
            <p className="easy-muted">
              {counts?.blocked
                ? 'Some items are blocked. Review the reasons above.'
                : `All observed items already have a sharing route for ${group.title}.`}
            </p>
          )}
        </>
      ) : null}
      {batchResults ? (
        <div className="easy-batch-results" aria-label="Share results">
          <h3>Share results</h3>
          <ul className="easy-dep-tree">
            {batchResults.map((result) => (
              <li key={result.itemId} className="easy-dep-row">
                <div>
                  <span className="easy-item-name">
                    <strong>{result.title}</strong>
                    <TypeBadge type={result.itemType} />
                  </span>
                  <StatusPill
                    status={
                      result.status === 'accepted_verified'
                        ? 'ok'
                        : result.status === 'accepted_unverified'
                          ? 'check'
                          : 'broken'
                    }
                    label={
                      result.status === 'accepted_verified'
                        ? '●  Shared and verified'
                        : result.status === 'accepted_unverified'
                          ? '●  Accepted — recheck could not confirm'
                          : result.status === 'refused'
                            ? '○  Portal refused'
                            : '○  Failed'
                    }
                  />
                  <p className="easy-muted">{result.detail}</p>
                  <Link to={`/items/${result.itemId}`}>Open {result.title}</Link>
                </div>
              </li>
            ))}
          </ul>
        </div>
      ) : null}
    </section>
  )
}
