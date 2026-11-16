import { useState } from 'react'
import { Link } from 'react-router-dom'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { contentApi } from '../../api/content'
import type { PortalItem } from '../../api/content-types'
import { itemSharingApi } from '../../api/item-sharing'
import { useConsoleSession } from '../auth/session-context'
import { RequestState } from '../../components/RequestState'
import { buildInvestigate } from './easy-builders'
import { StatusPill, TypeBadge } from './easy-kit'

export function EasyInvestigatePage() {
  const session = useConsoleSession()
  const queryClient = useQueryClient()
  const username = session.status?.identity?.username ?? ''
  const [report, setReport] = useState('')
  const [itemQuery, setItemQuery] = useState('')
  const [item, setItem] = useState<PortalItem | null>(null)
  const [ran, setRan] = useState(false)

  const itemParams = new URLSearchParams()
  if (itemQuery.trim()) itemParams.set('q', itemQuery.trim())
  const itemSearch = useQuery({
    queryKey: ['easy-investigate-items', session.status?.context_id, itemParams.toString()],
    queryFn: ({ signal }) => contentApi.search(itemParams, signal),
    enabled: session.canRead,
    retry: false,
    staleTime: 30_000,
  })
  const detail = useQuery({
    queryKey: ['content-detail', session.status?.context_id, item?.id],
    queryFn: ({ signal }) => contentApi.detail(item?.id ?? '', signal),
    enabled: ran && session.canRead && Boolean(item),
    retry: false,
    staleTime: 30_000,
  })
  const dependencies = useQuery({
    queryKey: ['dependencies', session.status?.context_id, item?.id],
    queryFn: ({ signal }) => contentApi.dependencies(item?.id ?? '', signal),
    enabled: ran && session.canRead && Boolean(item),
    retry: false,
    staleTime: 30_000,
  })
  const sharing = useQuery({
    queryKey: ['item-sharing', session.status?.context_id, item?.id],
    queryFn: ({ signal }) => itemSharingApi.read(item?.id ?? '', signal),
    enabled: ran && session.canRead && Boolean(item),
    retry: false,
    staleTime: 30_000,
  })
  const access = useQuery({
    queryKey: ['access', session.status?.context_id, item?.id, username],
    queryFn: ({ signal }) => contentApi.access(item?.id ?? '', username, signal),
    enabled: ran && session.canRead && Boolean(item) && Boolean(username),
    retry: false,
    staleTime: 30_000,
  })

  const result =
    detail.data && dependencies.data && sharing.data
      ? buildInvestigate(detail.data, dependencies.data, sharing.data, access.data ?? null)
      : null
  const loading = detail.isPending || dependencies.isPending || sharing.isPending
  const error = detail.error ?? dependencies.error ?? sharing.error

  function run() {
    if (!item) return
    setRan(true)
    void queryClient.invalidateQueries({ queryKey: ['content-detail'] })
    void queryClient.invalidateQueries({ queryKey: ['dependencies'] })
    void queryClient.invalidateQueries({ queryKey: ['item-sharing'] })
  }

  return (
    <div className="easy-page">
      <header className="easy-page-head">
        <div>
          <h1>Investigate — Someone reported a problem, what do I do?</h1>
          <p className="easy-muted">
            Paste what the user told you, pick the item, and read the step-by-step check timeline to
            find the exact cause in seconds.
          </p>
        </div>
      </header>
      <section className="easy-card easy-investigate-input" aria-label="What was reported">
        <label>
          <span>1. What did they tell you?</span>
          <input
            aria-label="What did they tell you?"
            value={report}
            onChange={(event) => setReport(event.currentTarget.value)}
            placeholder="“The map doesn't load the parcel boundaries layer”"
          />
        </label>
        <label>
          <span>2. Which item is it?</span>
          <input
            aria-label="Search items by name"
            value={itemQuery}
            onChange={(event) => setItemQuery(event.currentTarget.value)}
            placeholder="Search by name…"
          />
        </label>
        <button
          type="button"
          className="easy-button easy-button-navy"
          disabled={!item}
          onClick={run}
        >
          Run Investigation
        </button>
        <ul className="easy-pick-list easy-pick-inline">
          {(itemSearch.data?.items ?? []).slice(0, 5).map((entry) => (
            <li key={entry.id}>
              <button
                type="button"
                className={item?.id === entry.id ? 'easy-pick-selected' : ''}
                onClick={() => {
                  setItem(entry)
                  setRan(false)
                }}
              >
                <span className="easy-item-name">
                  <strong>{entry.title}</strong>
                  <TypeBadge type={entry.item_type} />
                </span>
                <span className="easy-muted">
                  {entry.item_type} · Owner: {entry.owner}
                </span>
              </button>
            </li>
          ))}
        </ul>
        {item ? (
          <p className="easy-muted">
            Investigating:{' '}
            <span className="easy-item-name">
              <strong>{item.title}</strong>
              <TypeBadge type={item.item_type} />
            </span>
            {report.trim() ? ` — report: “${report.trim()}”` : ''}
          </p>
        ) : null}
      </section>

      {ran && item ? (
        <>
          <RequestState loading={loading} error={error} hasData={Boolean(result)} />
          {result ? (
            <>
              <section className="easy-card" aria-label="Diagnostic timeline">
                <h2>
                  Diagnostic Timeline for &lsquo;{item.title}&rsquo;{' '}
                  <TypeBadge type={item.item_type} />
                </h2>
                <ol className="easy-timeline">
                  {result.steps.map((step, index) => (
                    <li
                      key={step.title}
                      className={`easy-timeline-step easy-timeline-${step.state}`}
                    >
                      <StatusPill
                        status={step.state}
                        label={
                          step.state === 'broken'
                            ? `✕  Step ${index + 1}: BROKEN`
                            : `✓  Step ${index + 1}: OK`
                        }
                      />
                      <div>
                        <strong>{step.title}</strong>
                        <p>{step.detail}</p>
                      </div>
                      <span className="easy-muted">{step.time}</span>
                    </li>
                  ))}
                </ol>
              </section>
              <section className="easy-card easy-cause" aria-label="Most likely cause">
                <StatusPill
                  status={result.steps.some((step) => step.state === 'broken') ? 'broken' : 'ok'}
                  label={
                    result.steps.some((step) => step.state === 'broken')
                      ? '✕  Root Cause Found'
                      : '●  No Root Cause Found'
                  }
                />
                <p className="easy-cause-text">{result.cause}</p>
                <p className="easy-cause-changed">What changed last: {result.changedLast}</p>
                <div className="easy-cause-actions">
                  <button type="button" className="easy-button easy-button-blue" onClick={run}>
                    Check again ↻
                  </button>
                  <Link className="easy-button easy-button-secondary" to={`/items/${item.id}`}>
                    Open Item Page →
                  </Link>
                </div>
              </section>
            </>
          ) : null}
        </>
      ) : (
        <p className="easy-muted">
          Pick an item above and run the investigation. The timeline checks what the item is, who
          can see it, which dependencies are healthy, and which one is broken.
        </p>
      )}
    </div>
  )
}
