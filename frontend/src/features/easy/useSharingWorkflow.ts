import { useRef, useState } from 'react'
import type { UseQueryResult } from '@tanstack/react-query'
import type { PortalItem } from '../../api/content-types'
import type { PortalGroup } from '../../api/directory-types'
import {
  groupSharingApi,
  type SharingApplyView,
  type SharingApproval,
  type SharingApprovalsPage,
  type SharingRequestView,
} from '../../api/group-sharing'
import type { DependencySharingPlan } from '../../api/group-sharing-dependencies'
import type { ItemSharingReport } from '../../api/item-sharing'
import {
  approvableTargets,
  runDependencyShare,
  type DependencyShareResult,
} from './dependency-sharing'

type SharingOperation = 'share' | 'unshare'
type Work = 'preview' | 'apply' | 'recovery' | 'batch'

interface SharingWorkflowOptions {
  item: PortalItem | null
  pair?: PortalItem | null
  group: PortalGroup | null
  username: string
  csrfToken: string
  operation: SharingOperation
  setOperation: (operation: SharingOperation) => void
  dependencyPlan: UseQueryResult<DependencySharingPlan>
  itemSharing: UseQueryResult<ItemSharingReport>
  approvals: UseQueryResult<SharingApprovalsPage>
}

export function useSharingWorkflow({
  item,
  pair = null,
  group,
  username,
  csrfToken,
  operation,
  setOperation,
  dependencyPlan,
  itemSharing,
  approvals,
}: SharingWorkflowOptions) {
  const [record, setRecord] = useState<SharingRequestView | null>(null)
  const [pairRecord, setPairRecord] = useState<SharingRequestView | null>(null)
  const [pairOutcome, setPairOutcome] = useState<SharingApplyView | null>(null)
  const [outcome, setOutcome] = useState<SharingApplyView | null>(null)
  const [confirmed, setConfirmed] = useState(false)
  const [busy, setBusy] = useState<Work | null>(null)
  const running = useRef(false)
  const [error, setError] = useState<string | null>(null)
  const [withDependencies, setWithDependencies] = useState(false)
  const [batchResults, setBatchResults] = useState<DependencyShareResult[] | null>(null)
  const [batchConfirmed, setBatchConfirmed] = useState(false)
  const [approvePair, setApprovePair] = useState(false)
  const [revokeBusy, setRevokeBusy] = useState<string | null>(null)

  function message(failure: unknown): string {
    return failure instanceof Error
      ? failure.message
      : 'The Console received an unexpected sharing error.'
  }

  async function run(work: Work, action: () => Promise<void>) {
    if (running.current) return
    running.current = true
    setError(null)
    setBusy(work)
    try {
      await action()
    } catch (failure) {
      const recoveryHint =
        work === 'apply' ? ' Review the saved request before starting another change.' : ''
      setError(message(failure) + recoveryHint)
    } finally {
      setBusy(null)
      running.current = false
    }
  }

  function toggleDependencies(value: boolean) {
    setWithDependencies(value)
    setBatchResults(null)
    setBatchConfirmed(false)
  }

  function resetSelection() {
    setRecord(null)
    setPairRecord(null)
    setPairOutcome(null)
    setOutcome(null)
    setConfirmed(false)
    setApprovePair(false)
    setError(null)
    toggleDependencies(false)
  }

  async function approve(itemId: string, groupId: string, itemTitle: string, groupTitle: string) {
    await groupSharingApi.recordApprovalPair(
      itemId,
      groupId,
      username,
      csrfToken,
      itemTitle,
      groupTitle,
    )
  }

  async function preview() {
    if (!item || !group || !username) return
    await run('preview', async () => {
      setOutcome(null)
      setConfirmed(false)
      if (approvePair) {
        try {
          await approve(item.id, group.id, item.title, group.title)
          if (pair) await approve(pair.id, group.id, pair.title, group.title)
          setApprovePair(false)
        } finally {
          void approvals.refetch()
        }
      }
      setPairRecord(null)
      setPairOutcome(null)
      const main = await groupSharingApi.preview(item.id, group.id, username, csrfToken, operation)
      // The paired map image layer always travels with its feature layer: both are previewed first.
      if (pair) {
        try {
          setPairRecord(
            await groupSharingApi.preview(pair.id, group.id, username, csrfToken, operation),
          )
        } catch (failure) {
          setRecord(null)
          throw new Error(
            `The paired map image layer "${pair.title}" could not be previewed, so nothing is offered for either layer. ${message(failure)}`,
          )
        }
      }
      setRecord(main)
    })
  }

  async function apply() {
    if (!record || !confirmed || !record.apply_available) return
    if (pair && !pairRecord?.apply_available) return
    if (
      record.item_id !== item?.id ||
      record.group_id !== group?.id ||
      record.operation !== operation
    ) {
      setError('The selection changed after this preview. Save a new preview before applying.')
      setConfirmed(false)
      return
    }
    await run('apply', async () => {
      setConfirmed(false)
      const result = await groupSharingApi.apply(record.id, csrfToken)
      setOutcome(result)
      setRecord(result.request)
      if (pairRecord && pair) {
        try {
          const second = await groupSharingApi.apply(pairRecord.id, csrfToken)
          setPairOutcome(second)
          setPairRecord(second.request)
        } catch (failure) {
          throw new Error(
            `The feature layer was changed but its paired map image layer "${pair.title}" was NOT. Preview and apply it again right away so both match. ${message(failure)}`,
          )
        }
      }
      void itemSharing.refetch()
      if (operation === 'share') void dependencyPlan.refetch()
    })
  }

  async function recovery() {
    if (!record) return
    await run('recovery', async () => {
      setConfirmed(false)
      const next = await groupSharingApi.recovery(record.id, csrfToken)
      setRecord(next)
      setOutcome(null)
      setOperation('unshare')
    })
  }

  async function applyWithDependencies() {
    if (!group || !username || !batchConfirmed || !dependencyPlan.data || dependencyPlan.isError)
      return
    const targets = approvableTargets(dependencyPlan.data)
    if (!targets.length) return
    await run('batch', async () => {
      setBatchResults(null)
      setBatchConfirmed(false)
      setBatchResults(
        await runDependencyShare(
          targets,
          group.id,
          username,
          csrfToken,
          groupSharingApi,
          (target) => approve(target.itemId, group.id, target.title, group.title),
        ),
      )
      void approvals.refetch()
      void itemSharing.refetch()
      void dependencyPlan.refetch()
    })
  }

  async function revokeApproval(approval: SharingApproval) {
    setError(null)
    setRevokeBusy(approval.id)
    try {
      await groupSharingApi.revokeApproval(approval.id, csrfToken)
      void approvals.refetch()
      if (operation === 'share' && item && group) void dependencyPlan.refetch()
    } catch (failure) {
      setError(message(failure))
    } finally {
      setRevokeBusy(null)
    }
  }

  return {
    record,
    pairRecord,
    pairOutcome,
    outcome,
    confirmed,
    setConfirmed,
    busy,
    error,
    withDependencies,
    batchResults,
    batchConfirmed,
    setBatchConfirmed,
    approvePair,
    setApprovePair,
    revokeBusy,
    preview,
    apply,
    recovery,
    applyWithDependencies,
    revokeApproval,
    toggleDependencies,
    resetSelection,
  }
}
