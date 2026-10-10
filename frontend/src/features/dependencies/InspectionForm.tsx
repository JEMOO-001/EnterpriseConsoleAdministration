import type { FormEvent } from 'react'
import { Link } from 'react-router-dom'

export function InspectionForm({
  itemId,
  username,
  includeUser = false,
  busy,
  onInspect,
}: {
  itemId: string
  username?: string
  includeUser?: boolean
  busy: boolean
  onInspect: (item: string, username: string) => void
}) {
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const data = new FormData(event.currentTarget)
    onInspect(
      String(data.get('item') ?? '')
        .trim()
        .toLowerCase(),
      String(data.get('username') ?? '').trim(),
    )
  }
  return (
    <form className="inspection-form" onSubmit={submit}>
      <label>
        Portal item ID
        <input
          name="item"
          defaultValue={itemId}
          required
          pattern="[a-fA-F0-9]{32}"
          minLength={32}
          maxLength={32}
          placeholder="32-character item ID"
          aria-describedby="item-id-help"
        />
      </label>
      {includeUser ? (
        <label>
          Username (leave blank to keep the selected user)
          <input
            name="username"
            defaultValue={username}
            maxLength={128}
            placeholder="Keep the selected user"
            aria-describedby="username-help"
          />
        </label>
      ) : null}
      <button className="button button-primary" disabled={busy}>
        {busy ? 'Inspecting…' : 'Run inspection'}
      </button>
      <p id="item-id-help">
        Choose an item in <Link to="/content">Content & apps</Link>, or paste its ID from the
        Portal.
      </p>
      {includeUser ? (
        <p id="username-help">
          Sign in to compare reported memberships for this username. This inspection does not sign
          in as the selected user or test their session. Choose the public audience explicitly in
          the advanced audience options.
        </p>
      ) : null}
    </form>
  )
}
