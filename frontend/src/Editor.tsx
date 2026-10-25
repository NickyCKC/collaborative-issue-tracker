import { useEffect, useRef, useState } from 'react'
import type { FormEvent, ReactNode } from 'react'

type Props = {
  title: string; children: ReactNode; submitLabel: string; destructive?: boolean; afterForm?: ReactNode
  onClose: () => void; onSubmit: (data: FormData) => Promise<void>
}

// Native dialog supplies keyboard focus containment and returns focus on close.
export default function Editor({ title, children, submitLabel, destructive, afterForm, onClose, onSubmit }: Props) {
  const dialog = useRef<HTMLDialogElement>(null)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  useEffect(() => {
    const element = dialog.current!
    element.showModal()
    return () => element.close()
  }, [])

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const data = new FormData(event.currentTarget)
    if (['name', 'title'].some(key => data.has(key) && !String(data.get(key)).trim())) {
      setError('Please enter a title or name containing more than spaces.')
      return
    }
    setError('')
    setSaving(true)
    try { await onSubmit(data) }
    catch (error) { setError(error instanceof Error ? error.message : 'Unable to save. Please try again.') }
    finally { setSaving(false) }
  }

  return <dialog ref={dialog} aria-labelledby="editor-title" onCancel={event => { event.preventDefault(); if (!saving) onClose() }}>
    <form onSubmit={submit}>
      <header className="dialog-heading"><h2 id="editor-title">{title}</h2><button type="button" className="icon-button" aria-label="Close dialog" disabled={saving} onClick={onClose}>×</button></header>
      <fieldset disabled={saving}>
        {children}
        {error && <p className="error" role="alert">{error}</p>}
        <footer className="dialog-actions">
          <button type="button" className="button secondary" onClick={onClose}>Cancel</button>
          <button className={`button ${destructive ? 'danger' : 'primary'}`} type="submit">{saving ? 'Working…' : submitLabel}</button>
        </footer>
      </fieldset>
    </form>
    {afterForm}
  </dialog>
}
