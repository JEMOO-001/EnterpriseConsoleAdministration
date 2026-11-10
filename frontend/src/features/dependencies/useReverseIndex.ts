import { useLayoutEffect, useState, useSyncExternalStore } from 'react'
import { useConsoleSession } from '../auth/session-context'
import {
  emptyReverseSnapshot,
  ReverseReferencesController,
} from './reverse-references-controller.ts'

const emptySnapshot = () => emptyReverseSnapshot

/**
 * The verified account's private index for one item. Account, sign-out/expiry and item changes
 * dispose the old scope before paint: its pending work is aborted and its evidence withheld.
 * Mounting reads saved status only; every batch and lookup is an explicit action.
 */
export function useReverseIndex(itemId: string) {
  const session = useConsoleSession()
  const signedIn = session.status?.state === 'authenticated' && Boolean(session.status.context_id)
  const context = signedIn ? (session.status?.context_id ?? '') : ''
  const [selection, setSelection] = useState(() => ({
    context,
    itemId,
    controller: new ReverseReferencesController(context, itemId),
  }))
  let current = selection
  if (selection.context !== context || selection.itemId !== itemId) {
    current = { context, itemId, controller: new ReverseReferencesController(context, itemId) }
    setSelection(current)
  }
  const scoped = current.controller

  useLayoutEffect(() => {
    scoped.activate()
    if (scoped.context) void scoped.load()
    return () => scoped.dispose()
  }, [scoped])
  const snapshot = useSyncExternalStore(scoped.subscribe, scoped.getSnapshot, emptySnapshot)

  return {
    signedIn,
    scopeKey: `${context}:${itemId}`,
    snapshot,
    canChange: scoped.canChange(),
    actions: {
      load: scoped.load,
      act: scoped.act,
      lookup: scoped.lookup,
      refresh: scoped.refresh,
      lookupUrl: scoped.lookupUrl,
      clearUrlReport: scoped.clearUrlReport,
    },
  }
}
