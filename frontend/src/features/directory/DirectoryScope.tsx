import type { ReactNode } from 'react'
import { ShieldCheck } from 'lucide-react'
import type { DirectoryEvidence } from '../../api/directory-types'

export function DirectoryScope({
  evidence,
  children,
}: {
  evidence: DirectoryEvidence
  children: ReactNode
}) {
  return (
    <div className="scope-notice">
      <ShieldCheck size={18} />
      <div>
        <strong>{evidence.scope} · Read only</strong>
        <p>{children}</p>
        <p>Read {new Date(evidence.checked_at).toLocaleString()}</p>
      </div>
    </div>
  )
}
