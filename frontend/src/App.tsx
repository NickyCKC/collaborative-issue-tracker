import { useCallback, useEffect, useState } from 'react'
import { api, ApiError, setCsrfToken } from './api'
import type { Auth } from './api'
import AuthForm from './AuthForm'
import Tracker from './Tracker'
import { SaveRecoveryCode } from './Recovery'

export default function App() {
  const [auth, setAuth] = useState<Auth | null>(null)
  const [recoveryCode, setRecoveryCode] = useState('')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [revision, setRevision] = useState(0)
  const [message, setMessage] = useState('')

  function signedIn(auth: Auth) {
    setCsrfToken(auth.csrf_token)
    setAuth({ user: auth.user, csrf_token: auth.csrf_token, expires_at: auth.expires_at })
    setRecoveryCode(auth.recovery_code ?? '')
    setMessage('')
  }

  const expired = useCallback(() => {
    setCsrfToken(null)
    setAuth(null)
    setRecoveryCode('')
    setMessage('Your session expired. Sign in again.')
  }, [])

  useEffect(() => {
    const controller = new AbortController()
    setLoading(true)
    setError('')
    api<Auth>('/auth/me', { signal: controller.signal }).then(auth => {
      if (!controller.signal.aborted) signedIn(auth)
    }).catch(error => {
      if (controller.signal.aborted) return
      if (error instanceof ApiError && error.status === 401) { setCsrfToken(null); setAuth(null) }
      else setError(error instanceof Error ? error.message : 'Cannot connect to the API.')
    }).finally(() => { if (!controller.signal.aborted) setLoading(false) })
    return () => controller.abort()
  }, [revision])

  async function logout() {
    try { await api('/auth/logout', { method: 'POST' }) }
    catch (error) { if (!(error instanceof ApiError && error.status === 401)) throw error }
    setCsrfToken(null)
    setAuth(null)
    setMessage('You have signed out.')
  }

  if (loading) return <main className="auth-page"><p role="status">Opening your workspace…</p></main>
  if (error) return <main className="auth-page"><section className="auth-card"><h1>Connection unavailable</h1><p className="error" role="alert">{error}</p><button className="button primary" onClick={() => setRevision(value => value + 1)}>Retry</button></section></main>
  return auth ? <><Tracker key={auth.user.id} auth={auth} onExpired={expired} onLogout={logout} />{recoveryCode && <SaveRecoveryCode code={recoveryCode} onClose={() => setRecoveryCode('')} />}</>
    : <AuthForm onSignedIn={signedIn} message={message} />
}
