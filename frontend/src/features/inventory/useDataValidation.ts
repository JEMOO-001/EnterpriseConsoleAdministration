import { useLayoutEffect, useState, useSyncExternalStore } from 'react'
import {
  DataValidationController,
  emptyDataValidationSnapshot,
} from './data-validation-controller.ts'

const emptySnapshot = () => emptyDataValidationSnapshot
const ignoreAction = () => undefined

/** Account changes drop private facts before paint; a saved URL reopens status only. */
export function useDataValidation(
  context: string,
  actionId: string,
  onAction: (id: string) => void,
) {
  const [selection, setSelection] = useState(() => ({
    context,
    controller: new DataValidationController(context, ignoreAction),
  }))
  let current = selection
  if (selection.context !== context) {
    current = { context, controller: new DataValidationController(context, ignoreAction) }
    setSelection(current)
  }
  const scoped = current.controller

  useLayoutEffect(() => {
    scoped.activate()
    return () => scoped.dispose()
  }, [scoped])
  useLayoutEffect(() => {
    scoped.updateCallback(onAction)
  }, [scoped, onAction])
  const snapshot = useSyncExternalStore(scoped.subscribe, scoped.getSnapshot, emptySnapshot)

  useLayoutEffect(() => {
    let active = true
    void (async () => {
      // A saved URL arriving during the first load waits for that same load; latest URL wins.
      if (!scoped.getSnapshot().options) await scoped.load()
      if (active && scoped.getSnapshot().actionId !== actionId) await scoped.open(actionId)
    })()
    return () => {
      active = false
    }
  }, [scoped, actionId])

  return {
    snapshot,
    actions: {
      load: scoped.load,
      retarget: scoped.retarget,
      preview: scoped.preview,
      apply: scoped.apply,
      refresh: scoped.refresh,
    },
  }
}
