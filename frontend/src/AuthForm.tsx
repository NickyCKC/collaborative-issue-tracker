import { useState } from 'react'
import type { FormEvent } from 'react'
import { api } from './api'
import type { Auth } from './api'

export default function AuthForm({ onSignedIn, message }: { onSignedIn: (auth: Auth) => void; message: string }) {
  const [mode, setMode] = useState<'login' | 'register' | 'recover'>('login')
  const register = mode === 'register'
  const recovery = mode === 'recover'
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const data = new FormData(event.currentTarget)
    setBusy(true)
    setError('')
    try {
      const auth = await api<Auth>(`/auth/${mode}`, {
        method: 'POST', body: JSON.stringify({ username: String(data.get('username')).trim().toLowerCase(), password: data.get('password'), ...(recovery ? { recovery_code: data.get('recovery_code') } : {}) }),
      })
      onSignedIn(auth)
    } catch (error) { setError(error instanceof Error ? error.message : 'Could not sign in. Please try again.') }
    finally { setBusy(false) }
  }

  return <main className="auth-page"><section className="auth-card">
    <div className="brand"><span className="brand-mark">it</span><span>Issue Tracker</span></div>
    <p className="eyebrow">A FOCUSED SPACE FOR YOUR TEAM</p>
    <h1>{recovery ? 'Recover your account.' : register ? 'Create your account.' : 'Welcome back.'}</h1>
    <p className="muted">{recovery ? 'Use your saved recovery code to set a new password. All previous sessions will be signed out.' : register ? 'Start with an account, then create a private workspace.' : 'Sign in to pick up where you left off.'}</p>
    {message && <p className="auth-message" role="status">{message}</p>}
    <form onSubmit={submit} key={mode}>
      <fieldset disabled={busy}>
        <label>Username<input name="username" required minLength={3} maxLength={32} pattern="[A-Za-z0-9_]{3,32}" autoComplete="username" autoCapitalize="none" spellCheck={false} /></label>
        {register && <p className="field-help muted">3–32 letters, numbers, or underscores. Usernames are case-insensitive.</p>}
        {recovery && <label>Saved recovery code<input name="recovery_code" type="password" required minLength={43} maxLength={43} autoComplete="off" /></label>}
        <label>{recovery ? 'New password' : 'Password'}<input name="password" type="password" required minLength={12} maxLength={128} autoComplete={register || recovery ? 'new-password' : 'current-password'} /></label>
        {register && <p className="field-help muted">Use a unique password with 12–128 characters.</p>}
        {error && <p className="error" role="alert">{error}</p>}
        <button className="button primary auth-submit">{busy ? 'Please wait…' : recovery ? 'Reset password' : register ? 'Create account' : 'Sign in'}</button>
      </fieldset>
    </form>
    <button className="text-button" disabled={busy} onClick={() => { setMode(register || recovery ? 'login' : 'register'); setError('') }}>{recovery ? 'Back to sign in' : register ? 'Already have an account? Sign in' : 'New here? Create an account'}</button>
    {!recovery && <button className="text-button" disabled={busy} onClick={() => { setMode('recover'); setError('') }}>Forgot password? Use recovery code</button>}
    <p className="muted small">Keep your recovery code private. Password recovery uses that code; no email reset is sent.</p>
  </section></main>
}
