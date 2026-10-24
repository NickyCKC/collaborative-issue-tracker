import { useState } from 'react'
import type { FormEvent } from 'react'
import { api } from './api'
import type { Auth } from './api'

export default function AuthForm({ onSignedIn, message }: { onSignedIn: (auth: Auth) => void; message: string }) {
  const [register, setRegister] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const data = new FormData(event.currentTarget)
    setBusy(true)
    setError('')
    try {
      const auth = await api<Auth>(register ? '/auth/register' : '/auth/login', {
        method: 'POST', body: JSON.stringify({ username: String(data.get('username')).trim().toLowerCase(), password: data.get('password') }),
      })
      onSignedIn(auth)
    } catch (error) { setError(error instanceof Error ? error.message : 'Could not sign in. Please try again.') }
    finally { setBusy(false) }
  }

  return <main className="auth-page"><section className="auth-card">
    <div className="brand"><span className="brand-mark">it</span><span>Issue Tracker</span></div>
    <p className="eyebrow">A FOCUSED SPACE FOR YOUR TEAM</p>
    <h1>{register ? 'Create your account.' : 'Welcome back.'}</h1>
    <p className="muted">{register ? 'Start with an account, then create a private workspace.' : 'Sign in to pick up where you left off.'}</p>
    {message && <p className="auth-message" role="status">{message}</p>}
    <form onSubmit={submit} key={register ? 'register' : 'login'}>
      <fieldset disabled={busy}>
        <label>Username<input name="username" required minLength={3} maxLength={32} pattern="[A-Za-z0-9_]{3,32}" autoComplete="username" autoCapitalize="none" spellCheck={false} /></label>
        {register && <p className="field-help muted">3–32 letters, numbers, or underscores. Usernames are case-insensitive.</p>}
        <label>Password<input name="password" type="password" required minLength={12} maxLength={128} autoComplete={register ? 'new-password' : 'current-password'} /></label>
        {register && <p className="field-help muted">Use a unique password with 12–128 characters.</p>}
        {error && <p className="error" role="alert">{error}</p>}
        <button className="button primary auth-submit">{busy ? 'Please wait…' : register ? 'Create account' : 'Sign in'}</button>
      </fieldset>
    </form>
    <button className="text-button" disabled={busy} onClick={() => { setRegister(!register); setError('') }}>{register ? 'Already have an account? Sign in' : 'New here? Create an account'}</button>
    <p className="muted small">Local development only. Account recovery is handled by the local operator.</p>
  </section></main>
}
