import type { LogInspection, LogLevel } from './monitoring'

export interface TailSelection {
  source: string
  level: LogLevel
}
export interface TailFrame {
  kind: 'window'
  trace_id: string
  poll_seconds: number
  window_seconds: number
  interpretation: string
  inspection: LogInspection
}
export function openLogTail(): WebSocket {
  const url = new URL('/api/logs/tail', window.location.href)
  url.protocol = url.protocol === 'https:' ? 'wss:' : 'ws:'
  return new WebSocket(url)
}

export function notifyTailSessionEnded(code: number, events: EventTarget = window): boolean {
  if (code !== 4401) return false
  events.dispatchEvent(new Event('console-session-expired'))
  return true
}
