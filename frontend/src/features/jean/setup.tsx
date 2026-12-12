import { useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Card, Tag } from './kit'

type SetupStatus = { configured: boolean; portal_url: string; source: string; restart_needed: boolean }

async function readStatus(signal: AbortSignal): Promise<SetupStatus> {
  const response = await fetch('/api/setup/status', { signal, headers: { Accept: 'application/json', 'X-Console-Request': '1' } })
  if (!response.ok) throw new Error('Setup status unavailable')
  return (await response.json()) as SetupStatus
}

async function saveUrl(portalUrl: string): Promise<SetupStatus> {
  const response = await fetch('/api/setup', {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json', Accept: 'application/json', 'X-Console-Request': '1' },
    body: JSON.stringify({ portal_url: portalUrl }),
  })
  if (!response.ok) {
    const body = (await response.json().catch(() => ({}))) as { detail?: unknown }
    throw new Error(typeof body.detail === 'string' ? body.detail : 'Could not save. Check the address.')
  }
  return (await response.json()) as SetupStatus
}

/** Setup: only the Portal address is required. No .env file. No password is asked or stored here. */
export function SetupCard() {
  const client = useQueryClient()
  const status = useQuery({ queryKey: ['jean-setup'], queryFn: ({ signal }) => readStatus(signal) })
  const [value, setValue] = useState('')
  const [message, setMessage] = useState<string | null>(null)
  const [failed, setFailed] = useState(false)
  const data = status.data
  return (
    <Card tone={data?.configured ? 'mint' : 'sand'}>
      <h2 style={{ marginTop: 0 }}>Portal address</h2>
      {status.isError ? <p role="alert">Could not read setup from the Console backend.</p> : null}
      {data ? (
        <p>
          <Tag tone={data.configured ? 'ok' : 'warn'}>{data.configured ? 'Configured' : 'Not configured yet'}</Tag>{' '}
          <span className="j-muted">{data.portal_url}</span>
        </p>
      ) : null}
      <form
        onSubmit={(event) => {
          event.preventDefault()
          setMessage(null)
          saveUrl(value.trim())
            .then((saved) => {
              setFailed(false)
              setMessage(saved.restart_needed ? 'Saved. Restart the Console once to use it.' : 'Saved.')
              void client.invalidateQueries({ queryKey: ['jean-setup'] })
            })
            .catch((error: Error) => {
              setFailed(true)
              setMessage(error.message)
            })
        }}
      >
        <input
          className="j-input"
          aria-label="Portal address"
          placeholder="https://your-server/portal"
          value={value}
          onChange={(event) => setValue(event.currentTarget.value)}
        />{' '}
        <button type="submit" className="j-btn" disabled={!value.trim()}>
          Save
        </button>
      </form>
      {message ? <p role={failed ? 'alert' : 'status'}>{message}</p> : null}
      <p className="j-muted">Saved on this machine only, from this machine only. Passwords and tokens are never stored here.</p>
    </Card>
  )
}
