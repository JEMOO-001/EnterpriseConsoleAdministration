import type {
  DependencyPlanReason,
  DependencySharingPlan,
  DependencySharingPlanRow,
} from '../../api/group-sharing-dependencies.ts'
import {
  sharingRecheckReasons,
  type SharingApplyView,
  type SharingRequestView,
} from '../../api/group-sharing.ts'

export interface DependencyShareTarget {
  itemId: string
  title: string
  itemType: string | null
}

/** Rows the batch would share, root first: every row the plan marked `share`. */
export function shareTargets(plan: DependencySharingPlan): DependencyShareTarget[] {
  const rows = [plan.root, ...plan.dependencies]
  return rows
    .filter((entry) => entry.plan === 'share' && entry.item_id !== null)
    .map((entry) => ({
      itemId: entry.item_id as string,
      title: entry.title ?? 'Untitled item',
      itemType: entry.item_type,
    }))
}

/**
 * Rows the batch confirm covers, root first: rows marked `share` plus rows
 * blocked only because no grant or approval covers them yet. The batch confirm
 * records one approval per item for these rows first (the root approval never
 * covers a layer), then each runs its own preview → confirm → apply → recheck.
 * Every other blocked reason stays excluded: the batch never attempts it.
 */
export function approvableTargets(plan: DependencySharingPlan): DependencyShareTarget[] {
  const rows = [plan.root, ...plan.dependencies]
  return rows
    .filter(
      (entry) =>
        entry.item_id !== null &&
        (entry.plan === 'share' ||
          (entry.plan === 'blocked' && entry.plan_reason === 'not_granted')),
    )
    .map((entry) => ({
      itemId: entry.item_id as string,
      title: entry.title ?? 'Untitled item',
      itemType: entry.item_type,
    }))
}

export interface DependencyPlanCounts {
  total: number
  share: number
  none: number
  blocked: number
}

/**
 * The dependencies the batch would share alongside the root item: the
 * approvable targets minus the root itself. Used by the share preview to
 * list what else the batch will share, so the operator sees the scope
 * before confirming. Empty when the batch covers only the root item.
 */
export function dependencyShareTargets(
  plan: DependencySharingPlan,
  rootItemId: string,
): DependencyShareTarget[] {
  return approvableTargets(plan).filter((target) => target.itemId !== rootItemId)
}

export function planCounts(plan: DependencySharingPlan): DependencyPlanCounts {
  const rows = [plan.root, ...plan.dependencies]
  return {
    total: rows.length,
    share: rows.filter((entry) => entry.plan === 'share').length,
    none: rows.filter((entry) => entry.plan === 'none').length,
    blocked: rows.filter((entry) => entry.plan === 'blocked').length,
  }
}

export function groupSharingWords(state: DependencySharingPlanRow['group_sharing']): string {
  if (state === 'shared') return 'Shared with this group'
  if (state === 'not_shared') return 'Not shared with this group'
  return 'Sharing unknown'
}

/** Plain words for why a row needs no change, or why the batch will not share it. */
export const dependencyPlanReasonText: Record<DependencyPlanReason, string> = {
  already_shared: 'Already shared with this group — nothing to do.',
  broad_sharing: 'Already open to the whole organization, so group members can already open it.',
  not_owned: 'Not owned by you — only the owner can share it through the Console.',
  unsupported_type:
    'Governed sharing supports Web Map, Web Mapping Application, Feature Service, Map Service, Image Service and Vector Tile Service items only — share this one in Portal itself.',
  shared_with_other_groups:
    'Shared with other groups, but not this one — sharing adds this group and keeps the others.',
  not_granted:
    'No Console grant or in-Console approval covers sharing this item with this group, for both share and unshare — approve it in the Console to share it.',
  fenced: 'Fenced by an earlier sharing action — it cannot be shared again yet.',
  evidence_unavailable:
    'Portal did not report this item, so sharing with the group could not be checked.',
  external_reference:
    'A service or external address, not a Portal item — it cannot be shared through the Console.',
}

export type DependencyShareStatus =
  'accepted_verified' | 'accepted_unverified' | 'refused' | 'failed'

export interface DependencyShareResult {
  itemId: string
  title: string
  itemType: string | null
  status: DependencyShareStatus
  detail: string
}

export interface DependencyShareApi {
  preview(
    itemId: string,
    groupId: string,
    username: string,
    csrfToken: string,
    operation: 'share' | 'unshare',
  ): Promise<SharingRequestView>
  apply(identifier: string, csrfToken: string): Promise<SharingApplyView>
}

/**
 * Share each target through the existing per-item preview → confirm → apply →
 * recheck path, one item at a time, in order. A failure on one item is recorded
 * with its reason and never stops the rest; an apply is never retried.
 */
export async function runDependencyShare(
  targets: DependencyShareTarget[],
  groupId: string,
  username: string,
  csrfToken: string,
  api: DependencyShareApi,
  approve?: (target: DependencyShareTarget) => Promise<void>,
): Promise<DependencyShareResult[]> {
  const results: DependencyShareResult[] = []
  for (const target of targets) {
    try {
      await approve?.(target)
      const record = await api.preview(target.itemId, groupId, username, csrfToken, 'share')
      if (!record.apply_available) {
        results.push({
          itemId: target.itemId,
          title: target.title,
          itemType: target.itemType,
          status: 'failed',
          detail: 'The saved preview can no longer be applied. Save a fresh preview for this item.',
        })
        continue
      }
      const outcome = await api.apply(record.id, csrfToken)
      if (outcome.native_receipt === 'accepted') {
        results.push({
          itemId: target.itemId,
          title: target.title,
          itemType: target.itemType,
          status: outcome.recheck === 'verified' ? 'accepted_verified' : 'accepted_unverified',
          detail:
            outcome.recheck === 'verified'
              ? 'Portal accepted the share and the recheck confirmed it.'
              : outcome.recheck_reason
                ? `Portal accepted the share. ${sharingRecheckReasons[outcome.recheck_reason]}`
                : 'Portal accepted the share, but the recheck could not confirm it — open the item to check.',
        })
      } else if (outcome.native_receipt === 'refused') {
        results.push({
          itemId: target.itemId,
          title: target.title,
          itemType: target.itemType,
          status: 'refused',
          detail: 'Portal refused the share. Inspect the saved request for this item.',
        })
      } else {
        results.push({
          itemId: target.itemId,
          title: target.title,
          itemType: target.itemType,
          status: 'failed',
          detail:
            'Portal’s reply was unknown. Do not repeat the apply — inspect the saved request for this item.',
        })
      }
    } catch (failure) {
      results.push({
        itemId: target.itemId,
        title: target.title,
        itemType: target.itemType,
        status: 'failed',
        detail:
          failure instanceof Error
            ? failure.message
            : 'The share could not be completed. Try this item on its own.',
      })
    }
  }
  return results
}
