import { Layers, Search, X } from 'lucide-react'
import { NavLink } from 'react-router-dom'
import { useState } from 'react'
import type { RefObject } from 'react'
import { sections } from '../config/sections'

interface SidebarProps {
  open: boolean
  isMobile: boolean
  panel: RefObject<HTMLElement | null>
  onClose: () => void
}
export function Sidebar({ open, isMobile, panel, onClose }: SidebarProps) {
  const [filter, setFilter] = useState('')
  const visible = sections.filter((section) =>
    section.title.toLowerCase().includes(filter.trim().toLowerCase()),
  )
  return (
    <aside
      ref={panel}
      id="console-navigation"
      className={`sidebar ${open ? 'sidebar-open' : ''}`}
      aria-label="Console sections"
      inert={isMobile && !open}
      aria-hidden={isMobile && !open}
      role={isMobile && open ? 'dialog' : undefined}
      aria-modal={isMobile && open ? true : undefined}
    >
      <div className="sidebar-brand">
        <span className="brand-symbol">
          <Layers size={21} />
        </span>
        <div>
          <strong>Enterprise Console</strong>
          <span>Enterprise administration</span>
        </div>
        <button
          className="icon-button mobile-close"
          onClick={onClose}
          aria-label="Close navigation"
        >
          <X size={20} />
        </button>
      </div>
      <label className="nav-search">
        <Search size={16} aria-hidden="true" />
        <input
          aria-label="Find a section"
          value={filter}
          onChange={(event) => setFilter(event.target.value)}
          placeholder="Find a section"
        />
      </label>
      <nav>
        {(['Workspace', 'Administration', 'Operations'] as const).map((group) => {
          const entries = visible.filter((section) => section.group === group)
          return entries.length ? (
            <div className="nav-group" key={group}>
              <h2>{group}</h2>
              {entries.map((section) => {
                const Icon = section.icon
                return (
                  <NavLink
                    key={section.id}
                    to={section.path}
                    end={section.path === '/'}
                    onClick={onClose}
                    className={({ isActive }) => `nav-link ${isActive ? 'nav-link-active' : ''}`}
                  >
                    <Icon size={18} aria-hidden="true" />
                    <span>{section.title}</span>
                    {section.status === 'planned' ? (
                      <span className="planned-dot" title="Planned section">
                        <span className="sr-only">Planned</span>
                      </span>
                    ) : null}
                  </NavLink>
                )
              })}
            </div>
          ) : null
        })}
        {visible.length === 0 ? <p className="nav-empty">No matching sections.</p> : null}
      </nav>
      <div className="sidebar-footer">
        <span className="mode-dot" aria-hidden="true" />
        <div>
          <strong>Read-only foundation</strong>
          <span>Portal changes are disabled</span>
        </div>
      </div>
    </aside>
  )
}
