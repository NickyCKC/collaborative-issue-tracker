import { useEffect, useRef, useState } from 'react'
import type { FormEvent, KeyboardEvent, ReactNode } from 'react'
import { ApiError } from './api'

type Props = {
  title: string; children: ReactNode; submitLabel: string; destructive?: boolean; afterForm?: ReactNode
  onClose: () => void; onSubmit: (data: FormData) => Promise<void>; onReload?: () => Promise<void>
}

// Native modality plus explicit keyboard cycling and focus restoration.
export default function Editor({ title, children, submitLabel, destructive, afterForm, onClose, onSubmit, onReload }: Props) {
  const dialog = useRef<HTMLDialogElement>(null)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [conflict, setConflict] = useState(false)
  useEffect(() => {
    const element = dialog.current!
    const previous = document.activeElement instanceof HTMLElement ? document.activeElement : null
    element.showModal()
    return () => { element.close(); if (previous?.isConnected) previous.focus() }
  }, [])

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const data = new FormData(event.currentTarget)
    if (['name', 'title'].some(key => data.has(key) && !String(data.get(key)).trim())) {
      setError('Please enter a title or name containing more than spaces.')
      return
    }
    setError('')
    setConflict(false)
    setSaving(true)
    try { await onSubmit(data) }
    catch (error) { setError(error instanceof Error ? error.message : 'Unable to save. Please try again.'); setConflict(error instanceof ApiError && error.status === 412) }
    finally { setSaving(false) }
  }

  function keepFocus(event: KeyboardEvent<HTMLDialogElement>) {
    if (event.key !== 'Tab') return
    const controls = Array.from(event.currentTarget.querySelectorAll<HTMLElement>('button, input, textarea, select, a[href], [tabindex]'))
      .filter(element => element.tabIndex >= 0 && !element.matches(':disabled') && !element.closest('[inert]') && element.getClientRects().length > 0)
    const first = controls[0], last = controls.at(-1)
    if (event.shiftKey && document.activeElement === first && last) { event.preventDefault(); last.focus() }
    else if (!event.shiftKey && document.activeElement === last && first) { event.preventDefault(); first.focus() }
  }

  return <dialog ref={dialog} aria-labelledby="editor-title" onKeyDown={keepFocus} onCancel={event => { event.preventDefault(); if (!saving) onClose() }}>
    <form onSubmit={submit}>
      <header className="dialog-heading"><h2 id="editor-title">{title}</h2><button type="button" className="icon-button" aria-label="Close dialog" disabled={saving} onClick={onClose}>×</button></header>
      <fieldset disabled={saving}>
        {children}
        {error && <p className="error" role="alert">{error}</p>}
        {conflict && onReload && <div><p>Your draft is still here. Copy any text you want to keep before reloading.</p><button type="button" className="button secondary" onClick={async () => {
          setSaving(true); try { await onReload() } catch (error) { setError(error instanceof Error ? error.message : 'Unable to reload.') } finally { setSaving(false) }
        }}>Reload latest record (discard draft)</button></div>}
        <footer className="dialog-actions">
          <button type="button" className="button secondary" onClick={onClose}>Cancel</button>
          <button className={`button ${destructive ? 'danger' : 'primary'}`} type="submit">{saving ? 'Working…' : submitLabel}</button>
        </footer>
      </fieldset>
    </form>
    {afterForm}
  </dialog>
}
