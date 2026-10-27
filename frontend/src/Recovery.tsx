import { useState } from 'react'
import type { Request } from './api'
import Editor from './Editor'

export function SaveRecoveryCode({ code, onClose }: { code: string; onClose: () => void }) {
  return <Editor title="Save your recovery code" submitLabel="I saved my code" onClose={onClose} onSubmit={async () => onClose()}>
    <p>Store this code somewhere private, separate from your password. You can use it once to reset a forgotten password. It is shown only now.</p>
    <label>Recovery code<input readOnly value={code} onFocus={event => event.target.select()} autoComplete="off" /></label>
    <p className="muted small">If you lose it while still signed in, generate a replacement from Recovery code. A replacement invalidates the old code.</p>
  </Editor>
}

export default function Recovery({ request, onClose }: { request: Request; onClose: () => void }) {
  const [code, setCode] = useState('')
  if (code) return <SaveRecoveryCode code={code} onClose={onClose} />
  return <Editor title="Generate recovery code" submitLabel="Generate replacement code" onClose={onClose} onSubmit={async data => {
    const result = await request<{ recovery_code: string }>('/auth/recovery-code', { method: 'POST', body: JSON.stringify({ password: data.get('password') }) })
    setCode(result.recovery_code)
  }}>
    <p>Confirm your password to generate a one-time recovery code. Any previous code will stop working.</p>
    <label>Current password<input name="password" type="password" required minLength={12} maxLength={128} autoComplete="current-password" /></label>
  </Editor>
}
