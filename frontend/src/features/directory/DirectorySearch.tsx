import { useId, useState, type FormEvent } from 'react'

export function DirectorySearch({
  query,
  label,
  help,
  busy,
  onSearch,
  onInspect,
  sortOptions,
  sort,
  order = 'asc',
}: {
  query: string
  label: string
  help: string
  busy: boolean
  onSearch: (query: string, sort: string, order: string) => void
  onInspect?: (username: string) => void
  sortOptions?: readonly { value: string; label: string }[]
  sort?: string
  order?: string
}) {
  const helpId = useId()
  const [error, setError] = useState<string | null>(null)
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const fields = new FormData(event.currentTarget)
    const value = String(fields.get('q') ?? '').trim()
    const action = (event.nativeEvent as SubmitEvent).submitter?.getAttribute('value')
    if (action === 'inspect' && onInspect) {
      if (!value || value.length > 128) {
        setError('Enter an exact Portal username between 1 and 128 characters.')
        return
      }
      onInspect(value)
    } else onSearch(value, String(fields.get('sort') ?? ''), String(fields.get('order') ?? 'asc'))
    setError(null)
  }
  return (
    <form className="inspection-form directory-search" onSubmit={submit}>
      <label>
        {label}
        <input name="q" maxLength={200} defaultValue={query} aria-describedby={helpId} />
      </label>
      {sortOptions ? (
        <>
          <label>
            Sort by
            <select name="sort" defaultValue={sort ?? sortOptions[0]?.value}>
              {sortOptions.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </select>
          </label>
          <label>
            Order
            <select name="order" defaultValue={order}>
              <option value="asc">Ascending</option>
              <option value="desc">Descending</option>
            </select>
          </label>
        </>
      ) : null}
      <button className="button button-primary" name="action" value="search" disabled={busy}>
        Apply filters
      </button>
      <button
        type="button"
        className="button button-secondary"
        disabled={busy}
        onClick={(event) => {
          event.currentTarget.form?.reset()
          setError(null)
          onSearch('', sortOptions?.[0]?.value ?? '', 'asc')
        }}
      >
        Clear filters
      </button>
      {onInspect ? (
        <details className="directory-advanced">
          <summary>Exact username lookup</summary>
          <p>
            Use the name above to read a known profile directly when it is missing from the index.
          </p>
          <button className="button button-secondary" name="action" value="inspect" disabled={busy}>
            Inspect exact username
          </button>
        </details>
      ) : null}
      <p id={helpId}>{help}</p>
      {error ? <p role="alert">{error}</p> : null}
    </form>
  )
}
