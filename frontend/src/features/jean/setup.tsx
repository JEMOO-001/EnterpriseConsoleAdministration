import { useState, type FormEvent, type ReactNode } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { setupApi, type SessionPreset, type SetupStatus, type SetupTarget } from '../../api/setup'
import { SignInForm } from '../auth/SignInForm'
import { useConsoleSession } from '../auth/session-context'
import { Card, PageTitle, Tag } from './kit'
import {
  SESSION_CHOICES,
  WIZARD_STEPS,
  cleanTargets,
  editableTargets,
  emptyTarget,
  keyFromLabel,
  overrideNotes,
  sessionSentence,
  targetProblems,
  wizardStep,
  type TargetKind,
} from './setup-model'
import { useSetupSave, useSetupStatus } from './use-setup'

/**
 * Console setup kept on this machine (.runtime/app-settings.json): Portal address, session length,
 * Server and gateway addresses. Changes are accepted only from a browser on the Console machine.
 * Nothing here asks for or stores a password or token, and nothing here changes Portal.
 */

function Notes({ notes }: { notes: string[] }) {
  if (!notes.length) return null
  return (
    <div role="note">
      {notes.map((note) => (
        <p key={note}>
          <Tag tone="warn">.env wins</Tag> {note}
        </p>
      ))}
    </div>
  )
}

function Outcome({ error, done }: { error: Error | null; done: ReactNode }) {
  if (error) return <p role="alert">{error.message}</p>
  return done ? <p role="status">{done}</p> : null
}

export function RestartNotice({ status }: { status: SetupStatus | undefined }) {
  if (!status?.restart_needed) return null
  return (
    <Card tone="sand">
      <Tag tone="warn">restart needed</Tag>{' '}
      <b>Saved. Restart the Console once so it uses the new setup.</b>
      <p className="j-muted" style={{ marginBottom: 0 }}>
        Stop the backend window (Ctrl+C) and start it again with{' '}
        <code>python scripts/backend.py serve</code>.
      </p>
    </Card>
  )
}

/** Portal address. The only required setting. */
export function SetupCard() {
  const status = useSetupStatus()
  const save = useSetupSave(setupApi.savePortal)
  const [value, setValue] = useState('')
  const data = status.data
  const locked = data?.environment_overrides.includes('portal_url') ?? false
  return (
    <Card tone={data?.configured ? 'mint' : 'sand'}>
      <h2 style={{ marginTop: 0 }}>Portal address</h2>
      {status.isError ? <p role="alert">{status.error.message}</p> : null}
      {data ? (
        <p>
          <Tag tone={data.configured ? 'ok' : 'warn'}>
            {data.configured ? 'Configured' : 'Not configured yet'}
          </Tag>{' '}
          <span className="j-muted">In use now: {data.portal_url}</span>
        </p>
      ) : null}
      {data?.saved_portal_url && data.saved_portal_url !== data.portal_url ? (
        <p>
          <Tag tone="warn">after restart</Tag> {data.saved_portal_url}
        </p>
      ) : null}
      {data ? <Notes notes={overrideNotes(data, ['portal_url'])} /> : null}
      <form
        onSubmit={(event) => {
          event.preventDefault()
          save.mutate(value.trim())
        }}
      >
        <label className="j-field">
          <span>Portal address, for example https://map.example.com/portal</span>
          <input
            className="j-input"
            placeholder="https://your-server/portal"
            value={value}
            disabled={locked}
            onChange={(event) => setValue(event.currentTarget.value)}
          />
        </label>
        <button
          type="submit"
          className="j-btn"
          disabled={!value.trim() || locked || save.isPending}
        >
          {save.isPending ? 'Saving…' : 'Save'}
        </button>
      </form>
      <Outcome
        error={save.error}
        done={save.isSuccess ? 'Saved. Restart the Console once to use it.' : null}
      />
      <p className="j-muted">
        Saved on this machine only, from this machine only. Passwords and tokens are never stored
        here.
      </p>
    </Card>
  )
}

/** Settings > Session: how long a sign-in lasts. */
export function SessionSettings() {
  const status = useSetupStatus()
  const save = useSetupSave(setupApi.saveSession)
  const data = status.data
  const [choice, setChoice] = useState<SessionPreset | null>(null)
  const current = data?.session.preset
  const picked = choice ?? (current && current !== 'custom' ? current : 'short')
  const locked = data
    ? data.environment_overrides.includes('session_idle_minutes') ||
      data.environment_overrides.includes('session_max_hours')
    : false
  return (
    <Card>
      <h2 style={{ marginTop: 0 }}>How long you stay signed in</h2>
      {status.isPending ? <p className="j-muted">Reading…</p> : null}
      {status.isError ? <p role="alert">{status.error.message}</p> : null}
      {data ? (
        <p>
          <Tag tone="info">now</Tag> {sessionSentence(data.session)}
        </p>
      ) : null}
      {data ? (
        <Notes notes={overrideNotes(data, ['session_idle_minutes', 'session_max_hours'])} />
      ) : null}
      <form
        onSubmit={(event) => {
          event.preventDefault()
          save.mutate(picked)
        }}
      >
        <fieldset className="j-fieldset" disabled={locked || !data}>
          <legend className="j-h">Choose one</legend>
          {SESSION_CHOICES.map((option) => (
            <label
              key={option.preset}
              className={`j-choice ${picked === option.preset ? 'on' : ''}`}
            >
              <input
                type="radio"
                name="session-length"
                value={option.preset}
                checked={picked === option.preset}
                onChange={() => setChoice(option.preset)}
              />
              <span>
                <b>{option.title}</b>
                <span className="j-muted" style={{ display: 'block' }}>
                  {option.detail}
                </span>
              </span>
            </label>
          ))}
        </fieldset>
        <button
          type="submit"
          className="j-btn"
          disabled={locked || !data || save.isPending || picked === current}
        >
          {save.isPending ? 'Saving…' : 'Save'}
        </button>
      </form>
      <Outcome
        error={save.error}
        done={
          save.isSuccess
            ? 'Saved. The time without use applies now; the longest time applies from your next sign-in.'
            : null
        }
      />
      <p className="j-muted">
        Portal decides the longest sign-in it allows. If Portal grants less, the Console signs you
        out sooner. The sign-in is never remembered after the browser closes.
      </p>
    </Card>
  )
}

function TargetFields({
  target,
  problems,
  onChange,
  onRemove,
}: {
  target: SetupTarget
  problems: string[]
  onChange: (next: SetupTarget) => void
  onRemove: () => void
}) {
  const server = target.kind === 'server'
  return (
    <div className="j-copy">
      <div className="j-two">
        <label className="j-field">
          <span>Name</span>
          <input
            className="j-input"
            value={target.label}
            maxLength={80}
            onChange={(event) => {
              const label = event.currentTarget.value
              const autoKey = !target.key || target.key === keyFromLabel(target.label)
              onChange({ ...target, label, key: autoKey ? keyFromLabel(label) : target.key })
            }}
          />
        </label>
        <label className="j-field">
          <span>Short id</span>
          <input
            className="j-input"
            value={target.key}
            maxLength={48}
            onChange={(event) => onChange({ ...target, key: event.currentTarget.value })}
          />
        </label>
      </div>
      <label className="j-field">
        <span>
          {server
            ? 'Server address, for example https://gis.example.com/server'
            : 'Gateway or web adaptor address, for example https://gis.example.com/portal'}
        </span>
        <input
          className="j-input"
          value={target.public_url}
          onChange={(event) => onChange({ ...target, public_url: event.currentTarget.value })}
        />
      </label>
      {server ? (
        <label className="j-field">
          <span>Admin address, for example https://gis-host.example.com:6443/arcgis/admin</span>
          <input
            className="j-input"
            value={target.admin_url ?? ''}
            onChange={(event) => onChange({ ...target, admin_url: event.currentTarget.value })}
          />
        </label>
      ) : null}
      {problems.map((problem) => (
        <p key={problem} className="j-problem">
          {problem}
        </p>
      ))}
      <button type="button" className="j-link" onClick={onRemove}>
        Remove
      </button>
    </div>
  )
}

const KIND_TEXT: Record<TargetKind, { title: string; add: string; none: string; why: string }> = {
  server: {
    title: 'ArcGIS Servers',
    add: 'Add a server',
    none: 'No servers added yet.',
    why: 'Servers > Services and Certificates read these. Only read-only checks run against them.',
  },
  gateway: {
    title: 'Gateways and web adaptors',
    add: 'Add a gateway',
    none: 'No gateways added yet.',
    why: 'Servers > Gateways checks that each address resolves and has a valid certificate.',
  },
}

/** Server or gateway addresses for the inventory. Shows one kind; saving keeps the other kind as it is. */
export function TargetsEditor({ kind }: { kind: TargetKind }) {
  const status = useSetupStatus()
  const save = useSetupSave(setupApi.saveTargets)
  const [draft, setDraft] = useState<SetupTarget[] | null>(null)
  const data = status.data
  const text = KIND_TEXT[kind]
  // Until the user edits, the list is whatever the backend has (saved here, else in use now).
  const all = draft ?? (data ? editableTargets(data) : [])
  const mine = all
    .map((target, index) => ({ target, index }))
    .filter((entry) => entry.target.kind === kind)
  const problems = all.map((target) => targetProblems(target, all))
  const valid = problems.every((list) => list.length === 0)
  const locked = data?.environment_overrides.includes('inventory_targets') ?? false
  function submit(event: FormEvent) {
    event.preventDefault()
    save.mutate(cleanTargets(all), { onSuccess: (saved) => setDraft(editableTargets(saved)) })
  }
  return (
    <Card>
      <h2 style={{ marginTop: 0 }}>{text.title}</h2>
      <p className="j-muted">{text.why}</p>
      {status.isError ? <p role="alert">{status.error.message}</p> : null}
      {data ? <Notes notes={overrideNotes(data, ['inventory_targets'])} /> : null}
      <form onSubmit={submit}>
        <fieldset className="j-fieldset" disabled={locked || !data}>
          {mine.length === 0 ? <p className="j-muted">{text.none}</p> : null}
          {mine.map(({ target, index }) => (
            <TargetFields
              key={index}
              target={target}
              problems={target.label || target.public_url ? problems[index] : []}
              onChange={(next) => setDraft(all.map((entry, at) => (at === index ? next : entry)))}
              onRemove={() => setDraft(all.filter((_, at) => at !== index))}
            />
          ))}
          <p style={{ display: 'flex', gap: 10, flexWrap: 'wrap' }}>
            <button
              type="button"
              className="j-btn2"
              onClick={() => setDraft([...all, emptyTarget(kind)])}
            >
              {text.add}
            </button>
            <button type="submit" className="j-btn" disabled={!valid || save.isPending}>
              {save.isPending ? 'Saving…' : 'Save addresses'}
            </button>
          </p>
        </fieldset>
      </form>
      <Outcome
        error={save.error}
        done={save.isSuccess ? 'Saved. Restart the Console once to use them.' : null}
      />
    </Card>
  )
}

/** A Home banner while the Portal address is still the placeholder. */
export function SetupBanner() {
  const status = useSetupStatus()
  if (!status.data || status.data.configured) return null
  return (
    <div style={{ marginBottom: 18 }}>
      <Card tone="sand">
        <div className="j-row">
          <Tag tone="warn">setup</Tag>
          <div className="grow">
            <b>The Console is not connected to your Portal yet.</b>
          </div>
          <Link className="j-btn" to="/setup">
            Start setup
          </Link>
        </div>
      </Card>
    </div>
  )
}

function StepNav({ step }: { step: string }) {
  return (
    <ol className="j-steps" aria-label="Setup steps">
      {WIZARD_STEPS.map((entry, index) => (
        <li key={entry.id}>
          <Link
            to={`/setup?step=${entry.id}`}
            aria-current={entry.id === step ? 'step' : undefined}
          >
            {index + 1}. {entry.label}
          </Link>
        </li>
      ))}
    </ol>
  )
}

function SignInStep({ status }: { status: SetupStatus | undefined }) {
  const session = useConsoleSession()
  const identity = session.status?.state === 'authenticated' ? session.status.identity : null
  return (
    <Card>
      <h2 style={{ marginTop: 0 }}>Sign in to Portal</h2>
      {status?.restart_needed ? (
        <p>
          <Tag tone="warn">restart first</Tag> A new address is used after a restart. Restart the
          Console, then come back to this step. You can also skip it and sign in later.
        </p>
      ) : identity ? (
        <p>
          <Tag tone="ok">signed in</Tag> as <b>{identity.username}</b> on{' '}
          {session.status?.portal_url}
        </p>
      ) : (
        <>
          <p className="j-muted">
            Use your Portal account. The password goes to Portal only and is never stored.
          </p>
          <SignInForm onSuccess={() => undefined} />
        </>
      )}
    </Card>
  )
}

function FinishStep({ status }: { status: SetupStatus | undefined }) {
  if (!status) return null
  const servers = status.saved_targets.filter((target) => target.kind === 'server').length
  const gateways = status.saved_targets.filter((target) => target.kind === 'gateway').length
  const rows: [string, boolean, string][] = [
    [
      'Portal address',
      status.configured,
      status.configured ? (status.saved_portal_url ?? status.portal_url) : 'Not set yet',
    ],
    ['Servers', servers > 0, servers ? `${servers} saved` : 'Optional, none yet'],
    ['Gateways', gateways > 0, gateways ? `${gateways} saved` : 'Optional, none yet'],
    ['Session', true, sessionSentence(status.session)],
  ]
  return (
    <Card tone={status.configured ? 'mint' : 'sand'}>
      <h2 style={{ marginTop: 0 }}>{status.configured ? 'Setup is done' : 'Almost there'}</h2>
      {rows.map(([name, ok, detail]) => (
        <div className="j-row" key={name}>
          <Tag tone={ok ? 'ok' : 'warn'}>{ok ? 'set' : 'not set'}</Tag>
          <div className="grow">
            <b>{name}</b> <span className="j-muted">{detail}</span>
          </div>
        </div>
      ))}
      {status.restart_needed ? (
        <p>
          <Tag tone="warn">restart needed</Tag> Restart the Console once so it uses this setup.
        </p>
      ) : null}
      <p className="j-muted">
        You can change all of this later in Settings &gt; Connections and Settings &gt; Session.
      </p>
      <Link className="j-btn" to="/home">
        Go to Home
      </Link>
    </Card>
  )
}

/** First-run setup: Portal, Sign in, Servers, Gateways, Finish. Every step after Portal is optional. */
export function SetupWizardPage() {
  const [params] = useSearchParams()
  const step = wizardStep(params.get('step'))
  const status = useSetupStatus()
  const index = WIZARD_STEPS.findIndex((entry) => entry.id === step)
  const back = index > 0 ? WIZARD_STEPS[index - 1].id : undefined
  const next = index < WIZARD_STEPS.length - 1 ? WIZARD_STEPS[index + 1].id : undefined
  return (
    <>
      <PageTitle>Set up the Console</PageTitle>
      <StepNav step={step} />
      <div className="j-grid">
        {step === 'portal' ? <SetupCard /> : null}
        {step === 'signin' ? <SignInStep status={status.data} /> : null}
        {step === 'servers' ? <TargetsEditor kind="server" /> : null}
        {step === 'gateways' ? <TargetsEditor kind="gateway" /> : null}
        {step === 'finish' ? <FinishStep status={status.data} /> : null}
        {step !== 'finish' && step !== 'signin' ? <RestartNotice status={status.data} /> : null}
      </div>
      <p style={{ display: 'flex', gap: 10, marginTop: 18 }}>
        {back ? (
          <Link className="j-btn2" to={`/setup?step=${back}`}>
            Back
          </Link>
        ) : null}
        {next ? (
          <Link className="j-btn" to={`/setup?step=${next}`}>
            {step === 'portal' ? 'Next' : 'Next (or skip)'}
          </Link>
        ) : null}
      </p>
    </>
  )
}
