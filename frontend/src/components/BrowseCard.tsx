import type { ReactNode } from 'react'

export function BrowseCard({
  title,
  subtitle,
  children,
  actions,
}: {
  title: ReactNode
  subtitle: ReactNode
  children: ReactNode
  actions: ReactNode
}) {
  return (
    <li className="browse-card">
      <article>
        <header>
          <h3>{title}</h3>
          <p className="browse-card-subtitle">{subtitle}</p>
        </header>
        {children}
        <footer className="browse-card-actions">{actions}</footer>
      </article>
    </li>
  )
}
