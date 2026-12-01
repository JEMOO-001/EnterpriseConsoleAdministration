import { useState, type ReactNode } from 'react'
import { useQuery } from '@tanstack/react-query'
import { contentApi } from '../../api/content'
import { directoryApi } from '../../api/directory'
import { itemSharingApi } from '../../api/item-sharing'
import { useConsoleSession } from '../auth/session-context'
import { EasySharingPage } from '../easy/EasySharingPage'
import { ConnectionGraph, type Finding } from './graph'
import { SHARING_TABS } from './sharing-tabs'
import { ItemKindFilter, kindTypes, type ItemKindId } from './ItemKindFilter'
import { ItemName } from './item-name'
import { Card, PageTitle, Popup, SubTabs, Tag, WriteTag } from './kit'

type Kind = 'person' | 'group'
type Subject = { kind: Kind; id: string; label: string }
type Item = { id: string; title: string }

function useSearch<T>(key: string, text: string, enabled: boolean, load: (q: URLSearchParams, s: AbortSignal) => Promise<T[]>, extra = '') {
  const session = useConsoleSession()
  const q = text.trim()
  return useQuery({
    queryKey: ['jean-conn', key, session.status?.context_id, q, extra],
    queryFn: ({ signal }) => load(new URLSearchParams({ ...(q ? { q } : {}), ...(extra ? { item_type: extra } : {}) }), signal),
    enabled: enabled && (q.length > 1 || Boolean(extra)),
  })
}

function Picker<T>({ label, text, onText, rows, onPick, name, note }: {
  label: string
  text: string
  onText: (value: string) => void
  rows: T[] | undefined
  onPick: (row: T) => void
  name: (row: T) => ReactNode
  note?: string
}) {
  return (
    <div>
      <input className="j-input" aria-label={label} placeholder={label} value={text} onChange={(e) => onText(e.currentTarget.value)} />
      {rows?.slice(0, 6).map((row, index) => (
        <div className="j-row" key={index}>
          <div className="grow">{name(row)}</div>
          <button type="button" className="j-btn2" onClick={() => onPick(row)}>
            Choose
          </button>
        </div>
      ))}
      {rows && rows.length === 0 ? <p className="j-muted">Nothing found.</p> : null}
      {note ? <p className="j-muted">{note}</p> : null}
    </div>
  )
}

const FINDING_TONE = { sharing_allows: 'ok', sharing_blocks: 'bad', unknown: 'warn' } as const
const FINDING_WORD = { sharing_allows: 'Allowed', sharing_blocks: 'Blocked', unknown: 'Unknown' } as const

export function ConnectionsPage({ fixedItem }: { fixedItem?: Item } = {}) {
  const session = useConsoleSession()
  const signedIn = session.canRead && session.status?.state === 'authenticated'
  const [kind, setKind] = useState<Kind>('person')
  const [subject, setSubject] = useState<Subject | null>(null)
  const [pickedItem, setItem] = useState<Item | null>(null)
  const item = fixedItem ?? pickedItem
  const [who, setWho] = useState('')
  const [what, setWhat] = useState('')
  const [kindId, setKindId] = useState<ItemKindId>('all')
  const [view, setView] = useState<'list' | 'graph'>('list')
  const [sharing, setSharing] = useState(false)

  const people = useSearch('u', who, signedIn && kind === 'person' && !subject, async (q, s) => (await directoryApi.users(q, s)).users)
  const groups = useSearch('g', who, signedIn && kind === 'group' && !subject, async (q, s) => (await directoryApi.groups(q, s)).groups)
  const items = useSearch('i', what, signedIn && !item, async (q, s) => (await contentApi.search(q, s)).items.filter((row) => row.item_type !== 'Map Service'), kindTypes(kindId))

  const ready = signedIn && subject && item
  const deps = useQuery({
    queryKey: ['jean-conn-deps', session.status?.context_id, item?.id],
    queryFn: ({ signal }) => contentApi.dependencies(item!.id, signal),
    enabled: Boolean(ready),
    retry: false,
  })
  const access = useQuery({
    queryKey: ['jean-conn-access', session.status?.context_id, item?.id, subject?.id],
    queryFn: ({ signal }) => contentApi.access(item!.id, subject!.id, signal),
    enabled: Boolean(ready) && subject?.kind === 'person',
    retry: false,
  })
  const itemGroups = useQuery({
    queryKey: ['jean-conn-groups', session.status?.context_id, item?.id],
    queryFn: ({ signal }) => itemSharingApi.read(item!.id, signal),
    enabled: Boolean(ready) && subject?.kind === 'group',
    retry: false,
  })

  const findings: Record<string, Finding> = {}
  for (const step of access.data?.steps ?? []) findings[step.node_key] = step.finding

  return (
    <>
      {fixedItem ? null : (
        <>
          <PageTitle>Sharing</PageTitle>
          <SubTabs tabs={SHARING_TABS} />
        </>
      )}
      {!signedIn ? (
        <Card tone="sand"><p>Sign in to see who can reach what.</p></Card>
      ) : (
        <>
          <div className="j-grid" style={{ gridTemplateColumns: 'repeat(auto-fit,minmax(300px,1fr))' }}>
            <Card tone="peach">
              <h2 style={{ marginTop: 0 }}>1. Who?</h2>
              <div className="j-sub" role="group" aria-label="Person or group">
                {(['person', 'group'] as const).map((k) => (
                  <button key={k} type="button" className={k === kind ? 'j-btn' : 'j-btn2'} aria-pressed={k === kind}
                    onClick={() => { setKind(k); setSubject(null); setWho('') }}>
                    {k === 'person' ? 'Person' : 'Group'}
                  </button>
                ))}
              </div>
              {subject ? (
                <p><Tag tone="info">{subject.kind}</Tag> <b>{subject.label}</b>{' '}
                  <button type="button" className="j-btn2" onClick={() => setSubject(null)}>Change</button></p>
              ) : kind === 'person' ? (
                <Picker label="Search people" text={who} onText={setWho} rows={people.data} name={(u) => `${u.full_name ?? u.username} (${u.username})`}
                  onPick={(u) => setSubject({ kind: 'person', id: u.username, label: u.full_name ?? u.username })} />
              ) : (
                <Picker label="Search groups" text={who} onText={setWho} rows={groups.data} name={(g) => g.title}
                  onPick={(g) => setSubject({ kind: 'group', id: g.id, label: g.title })} />
              )}
            </Card>
            {fixedItem ? null : (
            <Card tone="mint">
              <h2 style={{ marginTop: 0 }}>2. Which item?</h2>
              {item ? (
                <p><b>{item.title}</b>{' '}<button type="button" className="j-btn2" onClick={() => setItem(null)}>Change</button></p>
              ) : (
                <>
                <ItemKindFilter value={kindId} onChange={setKindId} />
                <Picker label="Search items by name" text={what} onText={setWhat} rows={items.data} name={(i) => <ItemName title={i.title} type={i.item_type} />}
                  onPick={(i) => setItem({ id: i.id, title: i.title })} note={kindId === 'all' ? 'Pick a kind above to browse without typing.' : undefined} />
                </>
              )}
            </Card>
            )}
          </div>
          {ready ? (
            <Card>
              <div style={{ display: 'flex', gap: 10, alignItems: 'center', flexWrap: 'wrap', marginBottom: 12 }}>
                <h2 style={{ margin: 0, flex: 1 }}>{subject.label} {subject.kind === 'group' ? 'and' : 'can see'} {subject.kind === 'group' ? item.title : access.data ? `${access.data.steps.filter((x) => x.finding === 'sharing_allows').length} of ${access.data.steps.length}` : '…'}</h2>
                <div role="group" aria-label="View">
                  {(['list', 'graph'] as const).map((v) => (
                    <button key={v} type="button" className={v === view ? 'j-btn' : 'j-btn2'} aria-pressed={v === view} onClick={() => setView(v)}>
                      {v === 'list' ? 'List' : 'Graph'}
                    </button>
                  ))}
                </div>
                <button type="button" className="j-btn" onClick={() => setSharing(true)}>Share…</button>
              </div>
              <WriteTag />
              {deps.isPending || (subject.kind === 'person' && access.isPending) ? <p role="status">Reading from Portal…</p> : null}
              {deps.isError || access.isError ? <p role="alert">Could not read this from Portal. Nothing was changed.</p> : null}
              {subject.kind === 'person' && access.data ? (
                <p>
                  <Tag tone={access.data.verdict === 'sharing_consistent' ? 'ok' : access.data.verdict === 'blocked_by_sharing' ? 'bad' : 'warn'}>
                    {access.data.verdict === 'sharing_consistent' ? 'Sharing allows it' : access.data.verdict === 'blocked_by_sharing' ? 'Blocked by sharing' : 'Not fully known'}
                  </Tag>{' '}
                  <span className="j-muted">Sharing settings only; real access was not tested.</span>
                </p>
              ) : null}
              {subject.kind === 'group' && itemGroups.data ? (
                <p>
                  {itemGroups.data.groups.some((g) => g.id === subject.id)
                    ? <Tag tone="ok">Item is shared with this group</Tag>
                    : <Tag tone="warn">Not seen among the item&apos;s groups</Tag>}{' '}
                  <span className="j-muted">Hidden groups are not ruled out.</span>
                </p>
              ) : null}
              {view === 'graph' && deps.data ? <ConnectionGraph report={deps.data} findings={findings} /> : null}
              {view === 'list' && subject.kind === 'person' && access.data ? (
                <div className="j-grid" style={{ gridTemplateColumns: 'repeat(auto-fit,minmax(300px,1fr))' }}>
                  {[
                    { head: 'Can see', rows: access.data.steps.filter((x) => x.finding === 'sharing_allows'), tone: '' as const },
                    { head: 'Cannot see or unknown', rows: access.data.steps.filter((x) => x.finding !== 'sharing_allows'), tone: 'rose' as const },
                  ].map((col) => (
                    <Card key={col.head} tone={col.tone}>
                      <h3 style={{ marginTop: 0 }}>{col.head} · {col.rows.length}</h3>
                      {col.rows.length === 0 ? <p className="j-muted">None.</p> : null}
                      {col.rows.slice(0, 12).map((step) => (
                        <div className="j-row" key={step.node_key}>
                          <div className="grow">
                            <ItemName title={step.title} type={step.item_type} />
                          </div>
                          <Tag tone={FINDING_TONE[step.finding]}>{FINDING_WORD[step.finding]}</Tag>
                          {step.finding === 'sharing_blocks' ? (
                            <button type="button" className="j-btn2" onClick={() => setSharing(true)}>Share…</button>
                          ) : null}
                        </div>
                      ))}
                      {col.rows.length > 12 ? <p className="j-muted">{col.rows.length - 12} more. Use Graph to see all.</p> : null}
                    </Card>
                  ))}
                </div>
              ) : null}
              {view === 'list' && subject.kind === 'group' && deps.data
                ? deps.data.nodes.map((node) => (
                    <div className="j-row" key={node.key}>
                      <div className="grow">
                        <ItemName title={node.item?.title ?? node.target} type={node.item?.item_type} />
                      </div>
                      <span className="j-muted">{node.item?.sharing ?? 'unknown'}</span>
                    </div>
                  ))
                : null}
            </Card>
          ) : null}
        </>
      )}
      {sharing ? (
        <Popup title="Share" onClose={() => setSharing(false)}>
          <p className="j-muted">You see Before and After and must tick confirm. Nothing is written until you do, and the backend keeps writes off by default.</p>
          <EasySharingPage />
        </Popup>
      ) : null}
    </>
  )
}
