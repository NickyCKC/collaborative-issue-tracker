import { useEffect, useRef, useState } from 'react'
import { ApiError, creationHeaders, versionHeaders } from './api'
import type { CreationAttempt, Activity, Comment, Request, Page } from './api'

export function History({ items }: { items: Activity[] }) {
  function detail(value: unknown): string {
    if (value === null) return 'Unassigned'
    if (typeof value === 'object' && value && 'before' in value && 'after' in value) return `${detail(value.before)} → ${detail(value.after)}`
    return String(value)
  }
  return <ol className="activity-list">{items.map(item => <li key={item.id}>
    <strong>{item.username ?? 'Earlier record'}</strong> · ISS-{item.issue_number} · {item.action.replaceAll('_', ' ')}
    <time>{new Date(item.created_at).toLocaleString()}</time>
    <ul>{Object.entries(item.details).map(([field, value]) => <li key={field}>{field.replaceAll('_', ' ')}: {detail(value)}</li>)}</ul>
  </li>)}</ol>
}

export default function Discussion({ projectId, issueId, userId, request }: { projectId: number; issueId: number; userId: number; request: Request }) {
  const attempt = useRef<CreationAttempt>(null)
  const [editingVersion, setEditingVersion] = useState(1)
  const [conflict, setConflict] = useState<number | null>(null)
  const base = `/projects/${projectId}/issues/${issueId}`
  const [comments, setComments] = useState<Comment[]>([])
  const [history, setHistory] = useState<Activity[]>([])
  const [commentCursor, setCommentCursor] = useState<number | null>(null)
  const [historyCursor, setHistoryCursor] = useState<number | null>(null)
  const [body, setBody] = useState('')
  const [editing, setEditing] = useState<number | null>(null)
  const [removing, setRemoving] = useState<number | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)
  async function load() {
    const [comments, history] = await Promise.all([request<Page<Comment>>(`${base}/comments`), request<Page<Activity>>(`${base}/activity`)])
    setComments(comments.items); setCommentCursor(comments.next_before_id); setHistory(history.items); setHistoryCursor(history.next_before_id)
  }
  useEffect(() => { let active = true; Promise.all([request<Page<Comment>>(`${base}/comments`), request<Page<Activity>>(`${base}/activity`)]).then(([comments, history]) => {
    if (active) { setComments(comments.items); setCommentCursor(comments.next_before_id); setHistory(history.items); setHistoryCursor(history.next_before_id) }
  }).catch(error => { if (active) setError(error.message) }).finally(() => { if (active) setLoading(false) }); return () => { active = false } }, [base])
  async function older(kind: 'comments' | 'activity') {
    setBusy(true); setError('')
    try {
      if (kind === 'comments') {
        const page = await request<Page<Comment>>(`${base}/comments?before_id=${commentCursor}`)
        setComments(items => [...items, ...page.items]); setCommentCursor(page.next_before_id)
      } else {
        const page = await request<Page<Activity>>(`${base}/activity?before_id=${historyCursor}`)
        setHistory(items => [...items, ...page.items]); setHistoryCursor(page.next_before_id)
      }
    } catch (error) { setError(error instanceof Error ? error.message : 'Unable to load older entries.') }
    finally { setBusy(false) }
  }
  async function save(method: string, id?: number) {
    setBusy(true); setError(''); setConflict(null)
    try {
      const payload = JSON.stringify({ body })
      const headers = method === 'POST' ? creationHeaders(attempt, payload) : versionHeaders(method === 'PUT' ? editingVersion : comments.find(comment => comment.id === id)!.version)
      await request(`${base}/comments${id ? `/${id}` : ''}`, { method, headers, ...(method === 'DELETE' ? {} : { body: payload }) })
      if (method !== 'DELETE') { setBody(''); setEditing(null); attempt.current = null }
      setRemoving(null); await load()
    } catch (error) { setError(error instanceof Error ? error.message : 'Unable to save comment.'); if (error instanceof ApiError && error.status === 412 && id) setConflict(id) }
    finally { setBusy(false) }
  }
  return <section className="discussion"><h3>Comments</h3>{loading && <p>Loading discussion…</p>}{error && <p role="alert" className="error">{error} <button className="button secondary" onClick={() => load().then(() => setError('')).catch(error => setError(error.message))}>Retry discussion</button></p>}
    {conflict && <button className="button secondary" disabled={busy} onClick={async () => {
      setBusy(true); try {
        const latest = await request<Comment>(`${base}/comments/${conflict}`)
        setComments(items => items.map(item => item.id === latest.id ? latest : item))
        if (editing === latest.id) { setBody(latest.body); setEditingVersion(latest.version) }
        setConflict(null); setError(''); setRemoving(null)
      } catch (error) { setError(error instanceof Error ? error.message : 'Unable to reload comment.') } finally { setBusy(false) }
    }}>Reload latest comment{editing ? ' (discard draft)' : ''}</button>}
    <ul className="comment-list">{comments.map(comment => <li key={comment.id}><strong>{comment.username ?? 'Deleted account'}</strong><time>{new Date(comment.updated_at).toLocaleString()}</time><p>{comment.body}</p>
      {comment.author_id === userId && <div className="workspace-buttons"><button className="text-button" disabled={busy} onClick={() => { setEditing(comment.id); setEditingVersion(comment.version); setBody(comment.body); setConflict(null) }}>Edit comment {comment.id}</button>
        {removing === comment.id ? <><button className="button danger" disabled={busy} onClick={() => save('DELETE', comment.id)}>Confirm delete comment</button><button className="button secondary" onClick={() => setRemoving(null)}>Keep comment</button></> : <button className="text-button" disabled={busy} onClick={() => setRemoving(comment.id)}>Delete comment {comment.id}</button>}</div>}
    </li>)}</ul>
    {commentCursor && <button className="button secondary" disabled={busy} onClick={() => older('comments')}>Load older comments</button>}
    {!loading && !comments.length && <p>No comments yet.</p>}
    <form onSubmit={event => { event.preventDefault(); if (body.trim()) save(editing ? 'PUT' : 'POST', editing ?? undefined) }}><fieldset disabled={busy}>
      <label>{editing ? 'Edit comment' : 'New comment'}<textarea required maxLength={5000} value={body} onChange={event => setBody(event.target.value)} rows={3} /></label>
      <button className="button primary" disabled={!body.trim()}>{busy ? 'Saving…' : editing ? 'Save comment' : 'Add comment'}</button>{editing && <button type="button" className="button secondary" onClick={() => { setEditing(null); setBody('') }}>Cancel edit</button>}
    </fieldset></form><h3>Activity history</h3><History items={history} />{historyCursor && <button className="button secondary" disabled={busy} onClick={() => older('activity')}>Load older issue activity</button>}
  </section>
}
