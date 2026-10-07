import { useId, useState, type FormEvent } from 'react'

export function DirectorySearch({
  query,
  label,
  help,
  busy,
  onSearch,
  onInspect,
}: {
  query: string
  label: string
  help: string
  busy: boolean
  onSearch: (query: string) => void
  onInspect?: (username: string) => void
}) {
  const helpId = useId()
  const [error, setError] = useState<string | null>(null)
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const value = String(new FormData(event.currentTarget).get('q') ?? '').trim()
    const action = (event.nativeEvent as SubmitEvent).submitter?.getAttribute('value')
    if (action === 'inspect' && onInspect) {
      if (!value || value.length > 128) {
        setError('Enter an exact Portal username between 1 and 128 characters.')
        return
      }
      onInspect(value)
    } else onSearch(value)
    setError(null)
  }
  return (
    <form className="inspection-form directory-search" onSubmit={submit}>
      <label>
        {label}
        <input name="q" maxLength={200} defaultValue={query} aria-describedby={helpId} />
      </label>
      <button className="button button-primary" name="action" value="search" disabled={busy}>
        Search
      </button>
      {onInspect ? (
        <button className="button button-secondary" name="action" value="inspect" disabled={busy}>
          Inspect exact username
        </button>
      ) : null}
      <p id={helpId}>{help}</p>
      {error ? <p role="alert">{error}</p> : null}
    </form>
  )
}
