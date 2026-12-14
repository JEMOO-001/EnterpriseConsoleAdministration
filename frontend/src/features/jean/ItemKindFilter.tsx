/** Category chips for item searches, so a search does not look through everything.
 *  A feature layer and its map image layer always share the same access, so only the feature layer is listed. */
export const ITEM_KINDS = [
  { id: 'all', label: 'All', types: '' },
  {
    id: 'apps',
    label: 'Apps',
    types: 'Web Mapping Application,Application,Dashboard,Web Experience,StoryMap',
  },
  { id: 'maps', label: 'Web maps', types: 'Web Map,Web Scene' },
  { id: 'services', label: 'Feature layers', types: 'Feature Service' },
] as const
export type ItemKindId = (typeof ITEM_KINDS)[number]['id']

export function kindTypes(id: ItemKindId): string {
  return ITEM_KINDS.find((k) => k.id === id)?.types ?? ''
}

export function ItemKindFilter({
  value,
  onChange,
  disabled,
}: {
  value: ItemKindId
  onChange: (id: ItemKindId) => void
  disabled?: boolean
}) {
  return (
    <div>
      <div className="j-chips" role="group" aria-label="What kind of item">
        {ITEM_KINDS.map((k) => (
          <button
            key={k.id}
            type="button"
            disabled={disabled}
            className={k.id === value ? 'j-chip j-chip-on' : 'j-chip'}
            aria-pressed={k.id === value}
            onClick={() => onChange(k.id)}
          >
            {k.label}
          </button>
        ))}
      </div>
      {value === 'services' ? (
        <p className="j-muted" style={{ margin: '6px 0 0' }}>
          Each feature layer's map image layer is found automatically and shared and unshared with
          it.
        </p>
      ) : null}
    </div>
  )
}
