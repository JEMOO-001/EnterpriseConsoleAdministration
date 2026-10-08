import { useEffect, useRef, useState } from 'react'
import {
  notifyTailSessionEnded,
  openLogTail,
  type TailFrame,
  type TailSelection,
} from '../../api/log-tail'
import { useConsoleSession } from '../auth/session-context'

type TailState = 'idle' | 'connecting' | 'running' | 'stopped' | 'failed'
const closeMessages: Record<number, string> = {
  4400: 'The source or tail selection was rejected.',
  4401: 'The signed-in session ended. Sign in again before restarting the tail.',
  4403: 'The connection must come from the configured Console origin.',
  4408: 'The tail connection timed out.',
  4409: 'The projected window exceeded the response bound.',
  4429: 'The Console has reached its tail connection limit.',
  4503: 'Operation storage is unavailable; no unrecorded tail continues.',
}

export function useLogTail() {
  const session = useConsoleSession()
  const context = session.status?.context_id
  const socket = useRef<WebSocket | null>(null)
  const [state, setState] = useState<TailState>('idle')
  const [message, setMessage] = useState('')
  const [received, setReceived] = useState<{ context: string; frame: TailFrame } | null>(null)
  const [selection, setSelection] = useState<TailSelection | null>(null)
  const canRead = session.canRead && session.status?.state === 'authenticated'
  useEffect(
    () => () => {
      const current = socket.current
      socket.current = null
      current?.close(1000)
    },
    [context, canRead],
  )

  function stop() {
    const current = socket.current
    socket.current = null
    current?.close(1000)
    setState('stopped')
    setMessage('Tail stopped. The last received window is historical evidence.')
  }
  function start(value: TailSelection) {
    if (!canRead || !context) return
    socket.current?.close(1000)
    const current = openLogTail()
    socket.current = current
    setReceived(null)
    setSelection(value)
    setState('connecting')
    setMessage('Connecting to the selected source…')
    current.onopen = () => {
      if (socket.current === current) current.send(JSON.stringify(value))
    }
    current.onmessage = (event) => {
      if (socket.current !== current) return
      try {
        if (typeof event.data !== 'string' || event.data.length > 1024 * 1024)
          throw new Error('Invalid frame')
        const frame = JSON.parse(event.data) as TailFrame
        if (
          frame.kind !== 'window' ||
          !frame.inspection ||
          !Array.isArray(frame.inspection.result?.logs)
        )
          throw new Error('Invalid frame')
        setReceived({ context, frame })
        setState('running')
        setMessage('Receiving recent source windows. Each window replaces the previous one.')
      } catch {
        socket.current = null
        current.close(1000)
        setState('failed')
        setMessage('The Console received an invalid tail frame.')
      }
    }
    current.onerror = () => {
      if (socket.current === current) {
        setState('failed')
        setMessage(
          'The tail connection could not be established. Check the Console connection and session.',
        )
      }
    }
    current.onclose = (event) => {
      if (socket.current !== current) return
      socket.current = null
      if (notifyTailSessionEnded(event.code)) setReceived(null)
      setState(event.code === 1000 ? 'stopped' : 'failed')
      setMessage(
        closeMessages[event.code] ??
          'The tail connection ended. Restart it to read a new source window.',
      )
    }
  }
  return {
    state,
    message,
    selection,
    frame: canRead && received && received.context === context ? received.frame : null,
    start,
    stop,
  }
}
