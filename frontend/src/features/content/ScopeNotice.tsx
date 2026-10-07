import { Shield } from 'lucide-react'
export function ScopeNotice({ scope, inventory = false }: { scope: string; inventory?: boolean }) {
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
