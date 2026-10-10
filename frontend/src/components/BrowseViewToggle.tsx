export type BrowseView = 'cards' | 'table'

export function BrowseViewToggle({
  view,
  onChange,
}: {
  view: BrowseView
  onChange: (view: BrowseView) => void
}) {
  return (
    <div className="browse-view" role="group" aria-label="Results view">
      <button
        type="button"
        className="button button-secondary"
        aria-pressed={view === 'cards'}
        onClick={() => onChange('cards')}
      >
        Cards
      </button>
      <button
        type="button"
        className="button button-secondary"
        aria-pressed={view === 'table'}
        onClick={() => onChange('table')}
      >
        Table
      </button>
    </div>
  )
}
