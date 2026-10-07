import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { authApi } from '../../api/auth'
import { SessionContext } from './session-context'
import { purgeSessionQueries } from './session-cache'

export function AuthProvider({ children }: { children: ReactNode }) {
  const client = useQueryClient()
  const [changing, setChanging] = useState(false)
  const operation = useRef(false)
  const query = useQuery({
    queryKey: ['auth-session'],
    queryFn: ({ signal }) => authApi.session(signal),
    retry: false,
    enabled: !changing,
    refetchInterval: 30_000,
    staleTime: 0,
  })
  const clearContent = useCallback(async () => {
    await purgeSessionQueries(client)
  }, [client])

  const change = useCallback(
    async (
      action: 'login' | 'logout' | 'anonymous',
      credentials?: { username: string; password: string },
    ) => {
      if (operation.current) throw new Error('A connection change is already in progress.')
      operation.current = true
      setChanging(true)
      await client.cancelQueries({ queryKey: ['auth-session'] })
      await clearContent()
      try {
        const status = await authApi.change(action, credentials)
        client.setQueryData(['auth-session'], status)
      } catch (error) {
        await client.invalidateQueries({ queryKey: ['auth-session'] })
        throw error
      } finally {
        operation.current = false
        setChanging(false)
      }
    },
    [client, clearContent],
  )

  const expire = useCallback(() => {
    if (operation.current) return
    operation.current = true
    setChanging(true)
    void (async () => {
      try {
        await client.cancelQueries({ queryKey: ['auth-session'] })
        await clearContent()
        await client.fetchQuery({
          queryKey: ['auth-session'],
          queryFn: ({ signal }) => authApi.session(signal),
          retry: false,
          staleTime: 0,
        })
      } catch {
        // fetchQuery records the failure; the boundary hides content until status is verified again.
      } finally {
        operation.current = false
        setChanging(false)
      }
    })()
  }, [client, clearContent])

  useEffect(() => {
    window.addEventListener('console-session-expired', expire)
    return () => window.removeEventListener('console-session-expired', expire)
  }, [expire])
  useEffect(() => {
    const refresh = () => {
      if (!operation.current && query.data?.state === 'authenticated') {
        void client.invalidateQueries({ queryKey: ['auth-session'] })
      }
    }
    window.addEventListener('console-content-read', refresh)
    return () => window.removeEventListener('console-content-read', refresh)
  }, [client, query.data?.state])
  useEffect(() => {
    if (query.data?.state !== 'authenticated' || !query.data.expires_at) return
    const delay = Math.max(250, new Date(query.data.expires_at).getTime() - Date.now() + 250)
    const timer = window.setTimeout(expire, delay)
    return () => window.clearTimeout(timer)
  }, [query.data?.state, query.data?.expires_at, expire])
  useEffect(() => {
    void purgeSessionQueries(client, query.isError ? undefined : query.data)
  }, [query.data, query.isError, client])

  return (
    <SessionContext.Provider
      value={{
        status: query.data,
        pending: query.isPending,
        changing,
        error: query.error,
        canRead: Boolean(
          query.data && query.data.state !== 'expired' && !changing && !query.isError,
        ),
        signIn: (username, password) => change('login', { username, password }),
        signOut: () => change('logout'),
        useAnonymous: () => change('anonymous'),
        retry: () => {
          void query.refetch()
        },
      }}
    >
      {children}
    </SessionContext.Provider>
  )
}
