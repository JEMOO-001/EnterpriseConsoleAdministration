import { useState, type FormEvent } from 'react'
export function ContentFilters({
  params,
  busy,
  onSearch,
}: {
  params: URLSearchParams
  busy: boolean
  onSearch: (params: URLSearchParams) => void
}) {
  const q = params.get('q') ?? ''
  const owner = params.get('owner') ?? ''
  const itemType = params.get('item_type') ?? ''
  const sharing = params.get('sharing') ?? ''
  const [draft, setDraft] = useState({ q, owner, item_type: itemType, sharing })
  const appliedKey = JSON.stringify([q, owner, itemType, sharing])
  const [previousApplied, setPreviousApplied] = useState(appliedKey)
  if (previousApplied !== appliedKey) {
    setPreviousApplied(appliedKey)
    setDraft({ q, owner, item_type: itemType, sharing })
  }
  function changeFilter(name: 'item_type' | 'sharing', value: string) {
    const nextDraft = { ...draft, [name]: value }
    setDraft(nextDraft)
    const next = new URLSearchParams()
    for (const [field, raw] of Object.entries(nextDraft)) {
      if (raw.trim()) next.set(field, raw.trim())
    }
    onSearch(next)
  }
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const values = new FormData(event.currentTarget)
    const next = new URLSearchParams()
    for (const name of ['q', 'owner', 'item_type', 'sharing']) {
      const value = String(values.get(name) ?? '').trim()
      if (value) next.set(name, value)
    }
    onSearch(next)
  }
  const filterCount = ['owner', 'item_type', 'sharing'].filter((name) => params.get(name)).length
  const hasFilters = Object.values(draft).some(Boolean)
  return (
    <form className="content-filters" onSubmit={submit}>
      <label className="search-query">
        Search content
        <input
          name="q"
          maxLength={200}
          value={draft.q}
          onChange={(event) => setDraft({ ...draft, q: event.currentTarget.value })}
          placeholder="Search by name or keywords"
        />
      </label>
      <button className="button button-primary" disabled={busy}>
        Search
      </button>
      {hasFilters ? (
        <button
          type="button"
          className="button button-secondary"
          disabled={busy}
          onClick={() => {
            setDraft({ q: '', owner: '', item_type: '', sharing: '' })
            onSearch(new URLSearchParams())
          }}
        >
          Show all
        </button>
      ) : null}
      <details className="browse-filters">
        <summary>Filters{filterCount ? ` (${filterCount})` : ''}</summary>
        <div className="browse-filter-fields">
          <label>
            Owner
            <input
              name="owner"
              maxLength={128}
              value={draft.owner}
              onChange={(event) => setDraft({ ...draft, owner: event.currentTarget.value })}
              placeholder="Any owner"
            />
          </label>
          <label>
            Item type
            <select
              name="item_type"
              value={draft.item_type}
              onChange={(event) => changeFilter('item_type', event.currentTarget.value)}
            >
              <option value="">All types</option>
              {[
                'Web Mapping Application',
                'Web Experience',
                'Dashboard',
                'StoryMap',
                'Web Map',
                'Web Scene',
                'Feature Service',
                'Map Service',
              ].map((type) => (
                <option key={type}>{type}</option>
              ))}
            </select>
          </label>
          <label>
            Sharing
            <select
              name="sharing"
              value={draft.sharing}
              onChange={(event) => changeFilter('sharing', event.currentTarget.value)}
            >
              <option value="">All visible</option>
              <option value="public">Public</option>
              <option value="org">Organization</option>
              <option value="shared">Groups</option>
              <option value="private">Private</option>
            </select>
          </label>
        </div>
      </details>
    </form>
  )
}
