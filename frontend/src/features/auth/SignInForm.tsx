import { useState, type FormEvent } from 'react'
import { useConsoleSession } from './session-context'

export function SignInForm({ onSuccess }: { onSuccess: () => void }) {
  const session = useConsoleSession()
  const [error, setError] = useState<string | null>(null)
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = event.currentTarget
    const fields = new FormData(form)
    const username = String(fields.get('username') ?? '').trim()
    const password = String(fields.get('password') ?? '')
    fields.delete('password')
    const passwordInput = form.elements.namedItem('password') as HTMLInputElement
    passwordInput.value = ''
    setError(null)
    try {
      await session.signIn(username, password)
      onSuccess()
    } catch (failure) {
      setError(
        failure instanceof Error ? failure.message : 'Sign-in could not be completed. Try again.',
      )
      passwordInput.focus()
    }
  }
  return (
    <form
      className="sign-in-form"
      onSubmit={(event) => {
        void submit(event)
      }}
    >
      <label htmlFor="portal-username">Portal username</label>
      <input
        id="portal-username"
        name="username"
        autoComplete="username"
        maxLength={128}
        required
        disabled={session.changing || session.pending || Boolean(session.error)}
      />
      <label htmlFor="portal-password">Password</label>
      <input
        id="portal-password"
        name="password"
        type="password"
        autoComplete="current-password"
        maxLength={512}
        required
        disabled={session.changing || session.pending || Boolean(session.error)}
      />
      {error ? (
        <p className="auth-error" role="alert">
          {error}
        </p>
      ) : null}
      <button
        className="button button-primary"
        type="submit"
        disabled={session.changing || session.pending || Boolean(session.error)}
      >
        {session.changing ? 'Connecting…' : 'Sign in to Portal'}
      </button>
    </form>
  )
}
