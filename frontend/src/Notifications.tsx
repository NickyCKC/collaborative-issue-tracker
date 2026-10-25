import { useEffect, useState } from 'react'
import type { DeliveryJob, DeliveryPage, InboxItem, Page, Request } from './api'
import Editor from './Editor'

export default function Notifications({ request, onClose, onOpen }: {
  request: Request; onClose: () => void; onOpen: (item: InboxItem) => Promise<void>
}) {
  const [items, setItems] = useState<InboxItem[]>([])
  const [cursor, setCursor] = useState<number | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [loaded, setLoaded] = useState(false)
  async function load(before?: number) {
    setBusy(true); setError('')
    try {
      const page = await request<Page<InboxItem>>(`/notifications${before ? `?before_id=${before}` : ''}`)
      setItems(items => before ? [...items, ...page.items] : page.items); setCursor(page.next_before_id); setLoaded(true)
    } catch (error) { setError(error instanceof Error ? error.message : 'Unable to load notifications.') }
    finally { setBusy(false) }
  }
  useEffect(() => { load() }, [])
  return <Editor title="Notifications" submitLabel="Done" onClose={onClose} onSubmit={async () => onClose()}>
    <p className="muted small">New assignments and comments appear here. Notifications may arrive shortly; refresh to check.</p>
    <button type="button" className="button secondary" disabled={busy} onClick={() => load()}>Refresh notifications</button>
    {error && <p role="alert" className="error">{error}</p>}{!loaded && busy && <p>Loading notifications...</p>}
    {loaded && !items.length && <p>No notifications yet.</p>}
    <ul className="notification-list">{items.map(item => <li key={item.id}>
      <strong>{item.read_at ? 'Read' : 'Unread'}</strong> · {item.actor_username ?? 'A teammate'} {item.kind === 'assignment' ? 'assigned you' : 'commented on'} ISS-{item.issue_number}
      <time>{new Date(item.created_at).toLocaleString()}</time>
      <div className="workspace-buttons">{item.issue_id && item.project_id && <button type="button" className="button secondary" disabled={busy} onClick={async () => {
        setBusy(true); setError(''); try { await onOpen(item) } catch (error) { setError(error instanceof Error ? error.message : 'Unable to open issue.') } finally { setBusy(false) }
      }}>Open issue ISS-{item.issue_number}</button>}
      {!item.read_at && <button type="button" className="text-button" disabled={busy} onClick={async () => {
        setBusy(true); setError(''); try { await request(`/notifications/${item.id}/read`, { method: 'PUT' }); await load() } catch (error) { setError(error instanceof Error ? error.message : 'Unable to mark notification read.') } finally { setBusy(false) }
      }}>Mark notification {item.id} read</button>}</div>
    </li>)}</ul>
    {cursor && <button type="button" className="button secondary" disabled={busy} onClick={() => load(cursor)}>Load older notifications</button>}
  </Editor>
}

export function Delivery({ workspaceId, request, onClose }: { workspaceId: number; request: Request; onClose: () => void }) {
  const [page, setPage] = useState<DeliveryPage | null>(null)
  const [items, setItems] = useState<DeliveryJob[]>([])
  const [state, setState] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const base = `/workspaces/${workspaceId}/notification-jobs`
  async function load(before?: number) {
    setBusy(true); setError('')
    try {
      const params = new URLSearchParams()
      if (state) params.set('state', state)
      if (before) params.set('before_id', String(before))
      const page = await request<DeliveryPage>(`${base}?${params}`)
      setPage(page); setItems(items => before ? [...items, ...page.items] : page.items)
    } catch (error) { setError(error instanceof Error ? error.message : 'Unable to load delivery jobs.') }
    finally { setBusy(false) }
  }
  useEffect(() => { load() }, [workspaceId, state])
  return <Editor title="Notification delivery" submitLabel="Done" onClose={onClose} onSubmit={async () => onClose()}>
    <p>Workspace delivery status. Automatic delivery stops after five failed attempts. Owners can retry a failed job.</p>
    {page && <p>{Object.entries(page.counts).map(([name, count]) => `${name}: ${count}`).join(' / ')}</p>}
    <label>Delivery state<select value={state} disabled={busy} onChange={event => setState(event.target.value)}><option value="">All states</option>{['pending', 'delivered', 'failed', 'cancelled'].map(value => <option key={value}>{value}</option>)}</select></label>
    <button type="button" className="button secondary" disabled={busy} onClick={() => load()}>Refresh delivery</button>
    {error && <p role="alert" className="error">{error}</p>}{busy && !page && <p>Loading delivery...</p>}
    {page && !items.length && <p>No matching delivery jobs.</p>}
    <ul className="notification-list">{items.map(job => <li key={job.id}><strong>{job.state}</strong> · ISS-{job.issue_number} · {job.kind} to {job.recipient}<p>Attempts: {job.attempts} / 5</p>
      {job.last_error && <p>{job.last_error}</p>}{job.state === 'pending' && job.attempts > 0 && <p>Next attempt after {new Date(job.available_at).toLocaleString()}</p>}
      {job.state === 'failed' && <button type="button" className="button secondary" disabled={busy} onClick={async () => {
        setBusy(true); setError(''); try { await request(`${base}/${job.id}/retry`, { method: 'POST' }); await load() } catch (error) { setError(error instanceof Error ? error.message : 'Unable to retry delivery.') } finally { setBusy(false) }
      }}>Retry job {job.id}</button>}
    </li>)}</ul>
    {page?.next_before_id && <button type="button" className="button secondary" disabled={busy} onClick={() => load(page.next_before_id!)}>Load older delivery jobs</button>}
  </Editor>
}
