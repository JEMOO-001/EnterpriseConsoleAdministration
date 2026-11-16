import { useState } from 'react'
import type { EasyStatus } from './easy-builders'
import { typeBadgeStyle } from './type-badge'

const pillText: Record<EasyStatus, string> = {
  ok: '●  OK',
  check: '▲  Check',
  broken: '✕  Broken',
  unknown: '○  Unknown',
}

export function StatusPill({ status, label }: { status: EasyStatus; label?: string }) {
  return (
    <span className={`easy-pill easy-pill-${status}`} role="status">
      {label ?? pillText[status]}
    </span>
  )
}

/**
 * Coloured type badge beside an item name. The type → colour map lives in
 * type-badge.ts; this only renders it, so every screen shows the same colour
 * for the same type. Unknown types get a neutral grey badge with the type
 * name; a missing type reads "Item", never blank.
 */
export function TypeBadge({ type }: { type: string | null | undefined }) {
  const style = typeBadgeStyle(type)
  return <span className={`easy-type-badge ${style.className}`}>{style.label}</span>
}

export function CopyId({ id, label = 'Copy ID' }: { id: string; label?: string }) {
  const [copied, setCopied] = useState(false)
  async function copy() {
    try {
      await navigator.clipboard.writeText(id)
      setCopied(true)
    } catch {
      setCopied(false)
    }
  }
  const short = id.length > 16 ? `${id.slice(0, 12)}…` : id
  return (
    <span className="easy-copy-id">
      <span className="easy-id-text" title={id}>
        ID: {short}
      </span>
      <button type="button" className="easy-copy-button" onClick={() => void copy()}>
        {copied ? 'Copied' : label}
      </button>
    </span>
  )
}

export function EmptyState({
  heading,
  detail,
  onCheckAgain,
}: {
  heading: string
  detail: string
  onCheckAgain?: () => void
}) {
  return (
    <section className="easy-empty" aria-label={heading}>
      <StatusPill status="ok" />
      <h2>{heading}</h2>
      <p>{detail}</p>
      {onCheckAgain ? (
        <button type="button" className="easy-button easy-button-check" onClick={onCheckAgain}>
          Check again ↻
        </button>
      ) : null}
    </section>
  )
}
