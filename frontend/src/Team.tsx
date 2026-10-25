import { useEffect, useState } from 'react'
import type { Invitation, Member, Request, Workspace } from './api'
import Editor from './Editor'

export default function Team({ workspace, members, request, onClose, onChanged }: {
  workspace: Workspace; members: Member[]; request: Request; onClose: () => void; onChanged: () => void
}) {
  const [invitations, setInvitations] = useState<Invitation[]>([])
  const [code, setCode] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [confirm, setConfirm] = useState<number | null>(null)
  const owner = workspace.role === 'owner'
  const base = `/workspaces/${workspace.id}`
  async function load() { setInvitations(await request<Invitation[]>(`${base}/invitations`)) }
  useEffect(() => { if (owner) load().catch(error => setError(error.message)) }, [workspace.id, owner])
  async function change(path: string, method: string, body?: object) {
    setBusy(true); setError('')
    try { await request(path, { method, ...(body ? { body: JSON.stringify(body) } : {}) }); onChanged() }
    catch (error) { setError(error instanceof Error ? error.message : 'Unable to update membership.') }
    finally { setBusy(false); setConfirm(null) }
  }
  return <Editor title="Workspace members" submitLabel={owner ? 'Create invitation' : 'Done'} onClose={onClose}
    onSubmit={async data => {
      if (!owner) { onClose(); return }
      const invite = await request<Invitation>(`${base}/invitations`, { method: 'POST', body: JSON.stringify({ username: data.get('username') }) })
      setCode(invite.token!); await load()
    }} afterForm={<section className="discussion">
      {error && <p role="alert" className="error">{error}</p>}
      <fieldset disabled={busy}><ul className="member-list">{members.map(member => <li key={member.user_id}>
        <strong>{member.username}</strong><span>{member.role}</span>
        {owner && <div className="workspace-buttons"><button type="button" className="button secondary" onClick={() => change(`${base}/members/${member.user_id}`, 'PUT', { role: member.role === 'owner' ? 'member' : 'owner' })}>{member.role === 'owner' ? 'Make member' : 'Make owner'} {member.username}</button>
          {confirm === member.user_id ? <><span>Remove access and clear assignments?</span><button className="button danger" onClick={() => change(`${base}/members/${member.user_id}`, 'DELETE')}>Confirm removal</button><button className="button secondary" onClick={() => setConfirm(null)}>Keep member</button></>
            : <button className="button secondary" onClick={() => setConfirm(member.user_id)}>Remove {member.username}</button>}</div>}
      </li>)}</ul>
      {owner && <><h3>Pending invitations</h3>{invitations.length === 0 && <p>No pending invitations.</p>}{invitations.map(invite => <p key={invite.id}>{invite.username} · expires {new Date(invite.expires_at).toLocaleString()} <button className="button secondary" onClick={async () => {
        setBusy(true); setError(''); try { await request(`${base}/invitations/${invite.id}`, { method: 'DELETE' }); setCode(''); await load() } catch (error) { setError(error instanceof Error ? error.message : 'Unable to revoke invitation.') } finally { setBusy(false) }
      }}>Revoke {invite.username}</button></p>)}</>}
      </fieldset></section>}>
    {owner ? <><label>Invite username<input name="username" required minLength={3} maxLength={32} pattern="[A-Za-z0-9_]+" /></label><p className="muted small">Share the code with this person. They must sign in with that username and choose Join workspace. Codes expire after 48 hours and work once.</p></> : <p>Owners manage the team. Members can work on issues and comments.</p>}
    {code && <label>Invitation code — shown only during this visit<input aria-label="Invitation code" readOnly value={code} onFocus={event => event.target.select()} /></label>}
  </Editor>
}
