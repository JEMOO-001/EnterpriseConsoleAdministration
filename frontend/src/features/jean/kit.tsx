import { useEffect, useRef, type ReactNode } from 'react'
import { NavLink } from 'react-router-dom'

export type Tone = '' | 'ok' | 'warn' | 'bad' | 'info'

export function Tag({ tone = '', children }: { tone?: Tone; children: ReactNode }) {
  return <span className={`j-tag ${tone ? `j-${tone}` : ''}`}>{children}</span>
}

export function Card({
  tone = '',
  children,
}: {
  tone?: '' | 'peach' | 'mint' | 'sand' | 'lav' | 'rose'
  children: ReactNode
}) {
  return <section className={`j-card ${tone ? `j-${tone}` : ''}`}>{children}</section>
}

export function PageTitle({ children }: { children: ReactNode }) {
  return <h1 className="j-title">{children}</h1>
}

export interface SubTab {
  to: string
  label: string
}

/** Round buttons under a page title. Each one is a real route, so the back button works. */
export function SubTabs({ tabs }: { tabs: SubTab[] }) {
  return (
    <nav className="j-sub" aria-label="Page sections">
      {tabs.map((tab) => (
        <NavLink key={tab.to} to={tab.to} end>
          {tab.label}
        </NavLink>
      ))}
    </nav>
  )
}

export function WriteTag() {
  return <span className="j-write">✎ Changes Portal · preview + confirm</span>
}

export function Bar({ percent }: { percent: number }) {
  const value = Math.max(0, Math.min(100, percent))
  return (
    <div className="j-bar" role="img" aria-label={`${Math.round(value)} percent`}>
      <i style={{ width: `${value}%` }} />
    </div>
  )
}

function useDialog(onClose: () => void) {
  const ref = useRef<HTMLDivElement>(null)
  const closeRef = useRef(onClose)
  closeRef.current = onClose
  useEffect(() => {
    const previous = document.activeElement as HTMLElement | null
    ref.current?.focus()
    function key(event: KeyboardEvent) {
      if (event.key === 'Escape') closeRef.current()
    }
    document.addEventListener('keydown', key)
    return () => {
      document.removeEventListener('keydown', key)
      previous?.focus()
    }
  }, [])
  return ref
}

/** Centered popup. Closing returns focus to where the user was; the page behind never changes. */
export function Popup({
  title,
  onClose,
  children,
  wide = false,
}: {
  title: string
  onClose: () => void
  children: ReactNode
  wide?: boolean
}) {
  const ref = useDialog(onClose)
  return (
    <div
      className="j-overlay"
      onMouseDown={(event) => event.target === event.currentTarget && onClose()}
    >
      <div
        className={wide ? 'j-pop j-pop-wide' : 'j-pop'}
        role="dialog"
        aria-modal="true"
        aria-label={title}
        tabIndex={-1}
        ref={ref}
      >
        <h2 style={{ margin: '0 0 12px', fontSize: 22 }}>{title}</h2>
        {children}
      </div>
    </div>
  )
}

export function SidePanel({
  title,
  onClose,
  children,
}: {
  title: string
  onClose: () => void
  children: ReactNode
}) {
  const ref = useDialog(onClose)
  return (
    <aside
      className="j-side"
      role="dialog"
      aria-modal="true"
      aria-label={title}
      tabIndex={-1}
      ref={ref}
    >
      <h2 style={{ margin: '0 0 12px', fontSize: 22 }}>{title}</h2>
      {children}
      <div style={{ marginTop: 20 }}>
        <button type="button" className="j-btn2" onClick={onClose}>
          Close
        </button>
      </div>
    </aside>
  )
}

/** Shown when an optional part is not configured: a page, never an error. */
export function NeedsConfig({
  title,
  detail,
  onConfigure,
}: {
  title: string
  detail: string
  onConfigure?: () => void
}) {
  return (
    <Card tone="sand">
      <div className="j-center">
        <Tag tone="warn">not configured yet</Tag>
        <h2 style={{ fontSize: 26, margin: '14px 0 8px' }}>{title}</h2>
        <p className="j-muted" style={{ maxWidth: 560, margin: '0 auto 18px', fontSize: 15 }}>
          {detail}
        </p>
        {onConfigure ? (
          <button type="button" className="j-btn" onClick={onConfigure}>
            Configure
          </button>
        ) : null}
      </div>
    </Card>
  )
}
