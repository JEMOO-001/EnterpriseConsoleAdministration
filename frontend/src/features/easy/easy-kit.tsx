import { useState } from 'react'
import type { EasyStatus } from './easy-builders'
import { typeBadgeStyle } from './type-badge'

/**
 * One status vocabulary everywhere a pill is shown without an explicit
 * label: Responding / Blocked / Not checked. "Check" is an internal
 * severity (a degraded check, a pending recheck); it is never a fourth
 * word on screen — it maps to Not checked, the same as a degraded health
 * check (see healthToEasy). "Not checked" means the Console never
 * established a verdict for the thing — it is neither OK nor an issue.
 * "Unknown" said the same thing but read like a verdict.
 */
const pillText: Record<EasyStatus, string> = {
  ok: '●  Responding',
  check: '▲  Not checked',
  broken: '✕  Blocked',
  unknown: '○  Not checked',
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
 * for the same type. Not checked types get a neutral grey badge with the type
 * name; a missing type reads "Item", never blank.
 */
export function TypeBadge({ type }: { type: string | null | undefined }) {
  const style = typeBadgeStyle(type)
  return <span className={`easy-type-badge ${style.className}`}>{style.label}</span>
}

export function CopyId({
  id,
  label = 'Copy ID',
  full = false,
}: {
  id: string
  label?: string
  /** Show the full ID instead of a truncated one. */
  full?: boolean
}) {
  const [copyState, setCopyState] = useState<'copy' | 'copied' | 'failed'>('copy')
  async function copy() {
    try {
      await navigator.clipboard.writeText(id)
      setCopyState('copied')
    } catch {
      setCopyState('failed')
    }
  }
  const short = full || id.length <= 16 ? id : `${id.slice(0, 12)}…`
  return (
    <span className="easy-copy-id">
      <span className="easy-id-text" title={id}>
        ID: {copyState === 'failed' ? id : short}
      </span>
      <button type="button" className="easy-copy-button" onClick={() => void copy()}>
        {copyState === 'copied' ? 'Copied' : label}
      </button>
      {copyState === 'failed' ? (
        <span className="easy-error" role="alert">
          Clipboard access failed. Select and copy the ID manually.
        </span>
      ) : null}
    </span>
  )
}

export function EmptyState({ heading, detail }: { heading: string; detail: string }) {
  return (
    <section className="easy-empty" aria-label={heading}>
      <StatusPill status="ok" />
      <h2>{heading}</h2>
      <p>{detail}</p>
    </section>
  )
}
