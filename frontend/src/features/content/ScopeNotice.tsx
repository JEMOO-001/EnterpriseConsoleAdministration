import { Shield } from 'lucide-react'
export function ScopeNotice({
  scope,
  inventory = false,
  compact = false,
}: {
  scope: string
  inventory?: boolean
  compact?: boolean
}) {
  if (compact)
    return (
      <div className="browse-scope">
        <span>{scope} · Read only</span>
        <details>
          <summary>About these results</summary>
          <p>
            {inventory
              ? 'Only indexed items visible to your account are listed. This may not include every item in the organization.'
              : 'Sharing is checked with your Console account. The selected user’s session and service operations are not tested.'}
          </p>
        </details>
      </div>
    )
  return (
    <div className="scope-notice">
      <Shield size={17} />
      <div>
        <strong>{scope} · Read only</strong>
        <p>
          {inventory
            ? 'Results include only items visible to this identity. Search is indexed; it is not a complete organization inventory.'
            : 'Item metadata and configuration are read using the Console identity. An individual user session and external services are not tested.'}
        </p>
      </div>
    </div>
  )
}
