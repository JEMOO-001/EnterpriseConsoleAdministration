import { createContext, useContext } from 'react'
import type { AuthStatus } from '../../api/auth-types'

export interface ConsoleSession {
  status: AuthStatus | undefined
  pending: boolean
  changing: boolean
  error: Error | null
  canRead: boolean
  signIn: (username: string, password: string) => Promise<void>
  signOut: () => Promise<void>
  useAnonymous: () => Promise<void>
  retry: () => void
}

export const SessionContext = createContext<ConsoleSession | null>(null)

export function useConsoleSession() {
  const session = useContext(SessionContext)
  if (!session) throw new Error('Console session provider is missing.')
  return session
}
