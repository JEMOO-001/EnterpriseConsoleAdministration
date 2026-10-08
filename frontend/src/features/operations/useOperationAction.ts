import { useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { useConsoleSession } from '../auth/session-context'

export function useOperationAction() {
  const client = useQueryClient()
  const session = useConsoleSession()
  const [state, setState] = useState<{
    context: string | undefined
    busy: boolean
    error: Error | null
  }>({
    context: undefined,
    busy: false,
    error: null,
  })
  const context = session.status?.context_id

  async function run(action: (context: string) => Promise<unknown>) {
    if (
      (state.context === context && state.busy) ||
      !context ||
      !session.canRead ||
      session.status?.state !== 'authenticated'
    )
      return
    setState({ context, busy: true, error: null })
    try {
      await action(context)
      await Promise.all(
        ['jobs', 'schedules', 'traces', 'self-health'].map((feature) =>
          client.invalidateQueries({ queryKey: [feature, context] }),
        ),
      )
      setState((current) =>
        current.context === context ? { context, busy: false, error: null } : current,
      )
    } catch (error) {
      setState((current) =>
        current.context === context
          ? {
              context,
              busy: false,
              error:
                error instanceof Error
                  ? error
                  : new Error(
                      'The operation could not finish. Retry after checking the Console connection.',
                    ),
            }
          : current,
      )
    }
  }
  return {
    run,
    busy: session.changing || (state.context === context && state.busy),
    error: state.context === context ? state.error : null,
  }
}
