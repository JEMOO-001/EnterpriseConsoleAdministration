import { useState, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { inventoryApi, type InventoryCategory, type InventoryResource } from '../../api/inventory'
import type { HealthStatus } from '../../api/types'
import { useConsoleSession } from '../auth/session-context'
import { useOperationsQuery } from '../operations/useOperationsQuery'
import { operationTime } from '../operations/format'
import { Card, NeedsConfig, SidePanel, Tag, type Tone } from './kit'
import {
  certificatesView,
  gatewaysView,
  matches,
  sectionState,
  servicesView,
  shortDate,
} from './servers-inventory'

const PER_VIEW = 8

/**
 * Latest saved inventory, or the fresh one after "Check again". Visiting a page only reads the
 * saved snapshot; an inspection runs only when the person presses the button.
 */
function useInventoryReport() {
  const latest = useOperationsQuery('inventory', [], inventoryApi.latest)
  const inspection = useOperationsQuery('inventory-run', [], inventoryApi.inspect, { valid: false })
  const current = inspection.data
  const saved = latest.data
  const report =
    current && (!saved || Date.parse(current.checked_at) >= Date.parse(saved.checked_at))
      ? current
      : saved
  return {
    report,
    loading: latest.isPending,
    checking: inspection.isFetching,
    error: inspection.error ?? latest.error,
    check: () => void inspection.refetch(),
  }
}

type Inventory = ReturnType<typeof useInventoryReport>

function CheckBar({ inventory }: { inventory: Inventory }) {
  const { report, checking } = inventory
  return (
    <div className="j-row" style={{ borderTop: 0, padding: '0 0 12px' }}>
      <div className="grow j-muted">
        {report
          ? `Last checked ${operationTime(report.checked_at)} · ${report.request_count} checks · read only`
          : 'Not checked yet · read only'}
      </div>
      <button type="button" className="j-btn2" disabled={checking} onClick={inventory.check}>
        {checking ? 'Checking… up to 90 seconds' : 'Check again'}
      </button>
    </div>
  )
}

/** Sign-in, loading, error, never-checked and not-configured states, before any rows. */
function Gate({
  inventory,
  category,
  what,
  setup,
  hasRows = false,
  children,
}: {
  inventory: Inventory
  hasRows?: boolean
  category: InventoryCategory
  what: string
  setup: string
  children: ReactNode
}) {
  const session = useConsoleSession()
  if (session.status?.state !== 'authenticated')
    return (
      <Card tone="sand">
        <p>Sign in to Portal to see {what}.</p>
        <Link className="j-btn" to="/signin">
          Sign in
        </Link>
      </Card>
    )
  if (inventory.loading) return <p role="status">Reading the last check…</p>
  const state = hasRows ? 'ready' : sectionState(inventory.report, category)
  return (
    <>
      <CheckBar inventory={inventory} />
      {inventory.error ? (
        <Card tone="rose">
          <p role="alert">
            The check could not finish. The last saved result is shown if there is one. Open Logs
            &gt; Console activity for the reason.
          </p>
        </Card>
      ) : null}
      {inventory.report?.limited ? (
        <p className="j-muted" role="status">
          The last check reached a limit. What it found is shown; anything it skipped is unknown.
        </p>
      ) : null}
      {state === 'not_collected' ? (
        <Card tone="sand">
          <Tag tone="warn">not checked yet</Tag>
          <h2 style={{ fontSize: 24, margin: '12px 0 6px' }}>No {what} saved yet</h2>
          <p className="j-muted">
            Press Check again to read them from your servers with your account. It only reads.
          </p>
        </Card>
      ) : state === 'not_configured' ? (
        <NeedsConfig
          title={`${what[0].toUpperCase()}${what.slice(1)} are not set up`}
          detail={setup}
        />
      ) : state === 'empty' ? (
        <Card tone="sand">
          <p>
            The last check found no {what}. If you expected some, check that your account can see
            them.
          </p>
        </Card>
      ) : (
        children
      )}
    </>
  )
}

function Pager({
  page,
  total,
  onPage,
}: {
  page: number
  total: number
  onPage: (page: number) => void
}) {
  if (total <= PER_VIEW) return null
  const last = Math.ceil(total / PER_VIEW) - 1
  return (
    <div
      style={{
        display: 'flex',
        gap: 10,
        alignItems: 'center',
        justifyContent: 'flex-end',
        marginTop: 12,
      }}
    >
      <span className="j-muted">
        {page * PER_VIEW + 1}-{Math.min(total, (page + 1) * PER_VIEW)} of {total}
      </span>
      <button
        type="button"
        className="j-btn2"
        disabled={page === 0}
        onClick={() => onPage(page - 1)}
      >
        Back
      </button>
      <button
        type="button"
        className="j-btn2"
        disabled={page >= last}
        onClick={() => onPage(page + 1)}
      >
        Next
      </button>
    </div>
  )
}

const HEALTH_TAG: Record<HealthStatus, [string, Tone]> = {
  healthy: ['Fine', 'ok'],
  degraded: ['Needs a look', 'warn'],
  down: ['Not working', 'bad'],
  unknown: ['Unknown', 'warn'],
}

/** Every fact and check behind a row, in a side panel so the list keeps its place. */
function Details({ resource, onClose }: { resource: InventoryResource; onClose: () => void }) {
  return (
    <SidePanel title={resource.name} onClose={onClose}>
      <div className="j-h">Details</div>
      {Object.entries(resource.facts).map(([name, value]) => (
        <div className="j-row" key={name}>
          <div className="grow j-muted">{name}</div>
          <div style={{ textAlign: 'right', overflowWrap: 'anywhere' }}>{value}</div>
        </div>
      ))}
      <div className="j-h" style={{ marginTop: 18 }}>
        Checks
      </div>
      {resource.observations.map((observation, index) => {
        const [word, tone] = HEALTH_TAG[observation.health]
        return (
          <div
            className="j-row"
            key={`${observation.source}-${index}`}
            style={{ alignItems: 'flex-start' }}
          >
            <Tag tone={tone}>{word}</Tag>
            <div className="grow">
              <div>{observation.message}</div>
              <div className="j-muted">
                {operationTime(observation.checked_at)}
                {observation.duration_ms !== null ? ` · ${observation.duration_ms} ms` : ''}
                {observation.failure ? ` · ${observation.failure}` : ''}
              </div>
            </div>
          </div>
        )
      })}
    </SidePanel>
  )
}

function Search({
  value,
  onChange,
  label,
}: {
  value: string
  onChange: (value: string) => void
  label: string
}) {
  return (
    <input
      className="j-input"
      style={{ marginBottom: 12 }}
      aria-label={label}
      placeholder={label}
      value={value}
      onChange={(event) => onChange(event.currentTarget.value)}
    />
  )
}

export function ServicesSection() {
  const inventory = useInventoryReport()
  const [query, setQuery] = useState('')
  const [page, setPage] = useState(0)
  const [open, setOpen] = useState<InventoryResource | null>(null)
  const all = servicesView(inventory.report)
  const rows = all.filter((row) => matches(query, row.name, row.kind, row.folder, row.server))
  const shown = rows.slice(page * PER_VIEW, (page + 1) * PER_VIEW)
  const stopped = all.filter((row) => row.tone === 'bad').length
  return (
    <Gate
      inventory={inventory}
      category="services"
      what="services"
      setup="The Console reads services from the ArcGIS Server sites listed on its backend. Add each site (kind server) to CONSOLE_INVENTORY_TARGETS in the backend .env, restart the backend, then press Check again."
    >
      <Card>
        <p className="j-muted" style={{ marginTop: 0 }}>
          {all.length} services · {stopped ? `${stopped} stopped` : 'none stopped'}. Stopped ones
          come first. Read only: start and stop stay in ArcGIS Server Manager for now.
        </p>
        <Search
          label="Find a service by name, type or folder"
          value={query}
          onChange={(value) => {
            setQuery(value)
            setPage(0)
          }}
        />
        {rows.length === 0 ? <p className="j-muted">No service matches.</p> : null}
        {shown.map((row) => (
          <div className="j-row" key={row.key}>
            <div className="grow">
              <b>{row.name}</b>
              <div className="j-muted">
                {row.kind} · {row.folder} · {row.server}
              </div>
            </div>
            <Tag tone={row.tone}>{row.word}</Tag>
            <button type="button" className="j-btn2" onClick={() => setOpen(row.resource)}>
              Details
            </button>
          </div>
        ))}
        <Pager page={page} total={rows.length} onPage={setPage} />
        <p className="j-muted">
          ArcGIS does not report CPU per service. Requests and response times are in Monitoring.
        </p>
      </Card>
      {open ? <Details resource={open} onClose={() => setOpen(null)} /> : null}
    </Gate>
  )
}

export function CertificatesSection() {
  const inventory = useInventoryReport()
  const [page, setPage] = useState(0)
  const [open, setOpen] = useState<InventoryResource | null>(null)
  const rows = certificatesView(inventory.report)
  const shown = rows.slice(page * PER_VIEW, (page + 1) * PER_VIEW)
  const attention = rows.filter((row) => row.tone === 'bad' || row.tone === 'warn').length
  return (
    <Gate
      inventory={inventory}
      category="certificates"
      hasRows={rows.length > 0}
      what="certificates"
      setup="Certificates are read from Portal and the ArcGIS Server sites listed on the backend. Add each site (kind server) to CONSOLE_INVENTORY_TARGETS in the backend .env, restart the backend, then press Check again."
    >
      <Card>
        <p className="j-muted" style={{ marginTop: 0 }}>
          {rows.length} certificates ·{' '}
          {attention ? `${attention} need a look` : 'none expire within 30 days'}. Soonest expiry
          first.
        </p>
        {shown.map((row) => (
          <div className="j-row" key={row.key}>
            <div className="grow">
              <b>{row.name}</b>
              <div className="j-muted">{row.where}</div>
            </div>
            <span className="j-muted">
              {row.validUntil
                ? `expires ${shortDate(row.validUntil)}${row.daysLeft !== null && row.daysLeft >= 0 ? ` · ${row.daysLeft} days` : ''}`
                : 'expiry not reported'}
            </span>
            <Tag tone={row.tone}>{row.word}</Tag>
            <button type="button" className="j-btn2" onClick={() => setOpen(row.resource)}>
              Details
            </button>
          </div>
        ))}
        <Pager page={page} total={rows.length} onPage={setPage} />
        <p className="j-muted">
          Read only. A renewal is done on the server, not here. Dates come from the last check; the
          days left are counted from today.
        </p>
      </Card>
      {open ? <Details resource={open} onClose={() => setOpen(null)} /> : null}
    </Gate>
  )
}

export function GatewaysSection() {
  const inventory = useInventoryReport()
  const [open, setOpen] = useState<InventoryResource | null>(null)
  const rows = gatewaysView(inventory.report)
  return (
    <Gate
      inventory={inventory}
      category="gateways"
      what="gateways"
      setup="A gateway is the address people and apps use (Web Adaptor or reverse proxy). Add its public address (kind gateway) to CONSOLE_INVENTORY_TARGETS in the backend .env, restart the backend, then press Check again."
    >
      <div className="j-grid j-g2">
        {rows.map((row) => (
          <Card
            key={row.key}
            tone={row.tone === 'ok' ? 'mint' : row.tone === 'bad' ? 'rose' : 'sand'}
          >
            <div className="j-row" style={{ borderTop: 0, paddingTop: 0 }}>
              <div className="grow">
                <h2 style={{ fontSize: 20, margin: 0 }}>{row.name}</h2>
                <div className="j-muted" style={{ overflowWrap: 'anywhere' }}>
                  {row.base}
                </div>
              </div>
              <Tag tone={row.tone}>{row.word}</Tag>
            </div>
            {row.checks.map((check) => (
              <div className="j-row" key={check.label}>
                <div className="grow">{check.label}</div>
                <Tag tone={check.tone}>{check.word}</Tag>
              </div>
            ))}
            <div className="j-row">
              <div className="grow">Web Adaptor / app pool</div>
              <Tag>Not checked here</Tag>
            </div>
            {row.note ? <p className="j-muted">{row.note}</p> : null}
            <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', marginTop: 8 }}>
              <button type="button" className="j-btn2" onClick={() => setOpen(row.resource)}>
                Details
              </button>
              <Link className="j-btn2" to="/servers/certificates">
                Certificates
              </Link>
              <Link className="j-btn2" to="/servers/machines">
                Machines
              </Link>
            </div>
          </Card>
        ))}
      </div>
      <p className="j-muted">
        Checked from the Console's own machine: name lookup, a verified secure connection, and the
        certificate it presents. It does not prove the app behind the gateway works.
      </p>
      {open ? <Details resource={open} onClose={() => setOpen(null)} /> : null}
    </Gate>
  )
}
