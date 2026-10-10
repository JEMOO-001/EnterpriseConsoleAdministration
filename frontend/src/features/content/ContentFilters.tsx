import type { FormEvent } from 'react'
export function ContentFilters({
  params,
  busy,
  onSearch,
}: {
  params: URLSearchParams
  busy: boolean
  onSearch: (params: URLSearchParams) => void
}) {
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
  return (
    <form className="content-filters" onSubmit={submit}>
      <label className="search-query">
        Filter by title or keywords
        <input
          name="q"
          maxLength={200}
          defaultValue={params.get('q') ?? ''}
          placeholder="Title, tags, or an ArcGIS search query"
        />
      </label>
      <label>
        Owner
        <input
          name="owner"
          maxLength={128}
          defaultValue={params.get('owner') ?? ''}
          placeholder="Any owner"
        />
      </label>
      <label>
        Item type
        <select name="item_type" defaultValue={params.get('item_type') ?? ''}>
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
        <select name="sharing" defaultValue={params.get('sharing') ?? ''}>
          <option value="">All visible</option>
          <option value="public">Public</option>
          <option value="org">Organization</option>
          <option value="shared">Groups</option>
          <option value="private">Private</option>
        </select>
      </label>
      <button className="button button-primary" disabled={busy}>
        Apply filters
      </button>
      <button
        type="button"
        className="button button-secondary"
        disabled={busy}
        onClick={(event) => {
          event.currentTarget.form?.reset()
          onSearch(new URLSearchParams())
        }}
      >
        Clear filters
      </button>
    </form>
  )
}
