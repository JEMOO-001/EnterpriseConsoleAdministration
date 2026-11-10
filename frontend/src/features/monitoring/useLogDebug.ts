import { useLayoutEffect, useState, useSyncExternalStore } from 'react'
import { emptyLogDebugSnapshot, LogDebugController } from './log-debug-controller.ts'

const emptySnapshot = () => emptyLogDebugSnapshot
const ignoreAction = () => undefined

/** Scope changes remove private facts immediately; URL reopening only reads saved status. */
export function useLogDebug(
  context: string,
  source: string,
  actionId: string,
  onAction: (id: string) => void,
  readOnly = false,
) {
  const [selection, setSelection] = useState(() => ({
    context,
    source,
    readOnly,
    controller: new LogDebugController(context, source, ignoreAction, { readOnly }),
  }))
  let current = selection
  // Replace scope before rendering evidence; construction performs no requests.
  if (
    selection.context !== context ||
    selection.source !== source ||
    selection.readOnly !== readOnly
  ) {
    current = {
      context,
      source,
      readOnly,
      controller: new LogDebugController(context, source, ignoreAction, { readOnly }),
    }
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

  // Before paint, clear the prior selection when browser navigation changes its action ID.
  useLayoutEffect(() => {
    if (scoped.getSnapshot().actionId !== actionId) void scoped.open(actionId)
  }, [scoped, actionId])

  return {
    snapshot,
    actions: {
      preview: scoped.preview,
      apply: scoped.apply,
      refresh: scoped.refresh,
      recheck: scoped.recheck,
    },
  }
}
