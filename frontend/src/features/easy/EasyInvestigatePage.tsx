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
import { useDebouncedQuery } from './useDebouncedQuery'

export function EasyInvestigatePage() {
  const session = useConsoleSession()
  const queryClient = useQueryClient()
  const username = session.status?.identity?.username ?? ''
  const signedIn = session.canRead && session.status?.state === 'authenticated'
  const [report, setReport] = useState('')
  const [itemQuery, setItemQuery] = useState('')
  const [item, setItem] = useState<PortalItem | null>(null)
  const [ran, setRan] = useState(false)

  const itemSearchTerm = useDebouncedQuery(itemQuery)
  const itemParams = new URLSearchParams()
  if (itemSearchTerm) itemParams.set('q', itemSearchTerm)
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
    enabled: ran && signedIn && Boolean(item),
    retry: false,
    staleTime: 30_000,
  })
  const dependencies = useQuery({
    queryKey: ['dependencies', session.status?.context_id, item?.id],
    queryFn: ({ signal }) => contentApi.dependencies(item?.id ?? '', signal),
    enabled: ran && signedIn && Boolean(item),
    retry: false,
    staleTime: 30_000,
  })
  const sharing = useQuery({
    queryKey: ['item-sharing', session.status?.context_id, item?.id],
    queryFn: ({ signal }) => itemSharingApi.read(item?.id ?? '', signal),
    enabled: ran && signedIn && Boolean(item),
    retry: false,
    staleTime: 30_000,
  })
  const access = useQuery({
    queryKey: ['access', session.status?.context_id, item?.id, username],
    queryFn: ({ signal }) => contentApi.access(item?.id ?? '', username, signal),
    enabled: ran && signedIn && Boolean(item) && Boolean(username),
    retry: false,
    staleTime: 30_000,
  })

  const loading =
    detail.isPending || dependencies.isPending || sharing.isPending || access.isPending
  const error = detail.error ?? dependencies.error ?? sharing.error ?? access.error
  const result =
    !loading && !error && detail.data && dependencies.data && sharing.data && access.data
      ? buildInvestigate(detail.data, dependencies.data, sharing.data, access.data)
      : null

  const verdict = result?.steps.some((step) => step.state === 'broken')
    ? 'broken'
    : result?.steps.some((step) => step.state === 'unknown')
      ? 'unknown'
      : 'ok'

  function run() {
    if (!item || !signedIn) return
    setRan(true)
    void queryClient.invalidateQueries({ queryKey: ['content-detail'] })
    void queryClient.invalidateQueries({ queryKey: ['dependencies'] })
    void queryClient.invalidateQueries({ queryKey: ['item-sharing'] })
    void queryClient.invalidateQueries({
      queryKey: ['access', session.status?.context_id, item.id, username],
    })
  }

  return (
    <div className="easy-page">
      <header className="easy-page-head">
        <div>
          <h1>Investigate — Someone reported a problem, what do I do?</h1>
          <p className="easy-muted">
            Pick an item to review its sharing and dependencies using your signed-in Portal account.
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
        {signedIn ? (
          <button
            type="button"
            className="easy-button easy-button-navy"
            disabled={!item}
            onClick={run}
          >
            Run Investigation
          </button>
        ) : (
          <Link className="easy-button easy-button-secondary" to="/signin">
            Sign in to investigate
          </Link>
        )}
        <RequestState
          loading={itemSearch.isPending}
          error={itemSearch.error}
          onRetry={() => void itemSearch.refetch()}
        />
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
                  <TypeBadge type={entry.item_type} /> · Owner: {entry.owner}
                </span>
              </button>
            </li>
          ))}
        </ul>
        {itemSearch.data && itemSearch.data.total > 5 ? (
          <p className="easy-muted">
            Showing 5 of {itemSearch.data.total} matches — refine your search to see more.
          </p>
        ) : null}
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
          <RequestState loading={loading} error={error} onRetry={run} />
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
                            ? `✕  Step ${index + 1}: Blocked`
                            : step.state === 'unknown'
                              ? `○  Step ${index + 1}: Not checked`
                              : `✓  Step ${index + 1}: Responding`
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
              <section
                className={`easy-card easy-cause easy-cause-${verdict}`}
                aria-label="Investigation result"
              >
                <StatusPill
                  status={verdict}
                  label={
                    verdict === 'broken'
                      ? '✕ Blocked — sharing needs review'
                      : verdict === 'unknown'
                        ? '○ Not checked — evidence incomplete'
                        : '✓ Responding'
                  }
                />
                <p className="easy-cause-text">{result.cause}</p>
                <p className="easy-cause-changed">{result.changedLast}</p>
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
          can see it, and which dependencies were observed.
        </p>
      )}
    </div>
  )
}
