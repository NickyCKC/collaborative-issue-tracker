import { useEffect, useRef, useState } from 'react'
import { api, ApiError, creationHeaders, versionHeaders } from './api'
import type { Auth, Issue, Member, Project, Workspace } from './api'
import Editor from './Editor'
import Team from './Team'
import Discussion, { History } from './Discussion'
import Notifications, { Delivery } from './Notifications'
import Recovery from './Recovery'
import type { Activity, IssuePage, Page, CreationAttempt } from './api'

const statusLabels = { todo: 'To do', in_progress: 'In progress', done: 'Done' }
type Modal = { kind: 'project'; project?: Project } | { kind: 'issue'; issue?: Issue }
  | { kind: 'delete-project'; project: Project } | { kind: 'delete-issue'; issue: Issue }
  | { kind: 'workspace'; workspace?: Workspace } | { kind: 'members' } | { kind: 'join' } | { kind: 'activity' }
  | { kind: 'notifications' } | { kind: 'delivery' } | { kind: 'recovery' }

function message(error: unknown) {
  return error instanceof Error ? error.message : 'Something went wrong. Please try again.'
}

export default function Tracker({ auth, onExpired, onLogout }: { auth: Auth; onExpired: () => void; onLogout: () => Promise<void> }) {
  const issueAttempt = useRef<CreationAttempt>(null)
  const [workspaces, setWorkspaces] = useState<Workspace[]>([])
  const [workspaceId, setWorkspaceId] = useState<number | null>(null)
  const [loadingWorkspaces, setLoadingWorkspaces] = useState(true)
  const [members, setMembers] = useState<Member[]>([])
  const [loggingOut, setLoggingOut] = useState(false)
  const [projects, setProjects] = useState<Project[]>([])
  const [projectId, setProjectId] = useState<number | null>(null)
  const [issues, setIssues] = useState<Issue[]>([])
  const [page, setPage] = useState<IssuePage | null>(null)
  const [filters, setFilters] = useState({ q: '', status: '', priority: '', assignee: '' })
  const [searchText, setSearchText] = useState('')
  const [cursors, setCursors] = useState<Record<string, string>[]>([{}])
  const [activityCursor, setActivityCursor] = useState<number | null>(null)
  const [activityError, setActivityError] = useState('')
  const [loadingProjects, setLoadingProjects] = useState(true)
  const [loadingIssues, setLoadingIssues] = useState(false)
  const [error, setError] = useState('')
  const [revision, setRevision] = useState(0)
  const [modal, setModal] = useState<Modal | null>(null)
  const [view, setView] = useState<'list' | 'board'>('list')
  const [activity, setActivity] = useState<Activity[]>([])
  const [notice, setNotice] = useState('')

  useEffect(() => { if (modal?.kind !== 'issue') issueAttempt.current = null }, [modal])

  const workspace = workspaces.find(item => item.id === workspaceId)
  const workspaceName = workspace?.name ?? 'Your workspaces'
  const isOwner = workspace?.role === 'owner'

  async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
    try { return await api<T>(path, options) }
    catch (error) {
      if (error instanceof ApiError && error.status === 401) onExpired()
      throw error
    }
  }

  useEffect(() => {
    const controller = new AbortController()
    setLoadingWorkspaces(true)
    setError('')
    request<Workspace[]>('/workspaces', { signal: controller.signal }).then(items => {
      if (controller.signal.aborted) return
      setWorkspaces(items)
      setWorkspaceId(current => items.some(item => item.id === current) ? current : items[0]?.id ?? null)
    }).catch(error => { if (!controller.signal.aborted) setError(message(error)) })
      .finally(() => { if (!controller.signal.aborted) setLoadingWorkspaces(false) })
    return () => controller.abort()
  }, [revision])

  useEffect(() => {
    const controller = new AbortController()
    setProjects([])
    setMembers([])
    if (workspaceId === null) { setProjectId(null); setLoadingProjects(false); return }
    setLoadingProjects(true)
    Promise.all([
      request<Project[]>(`/workspaces/${workspaceId}/projects`, { signal: controller.signal }),
      request<Member[]>(`/workspaces/${workspaceId}/members`, { signal: controller.signal }),
    ]).then(([projects, members]) => {
      if (controller.signal.aborted) return
      setProjects(projects)
      setMembers(members)
      setProjectId(current => projects.some(project => project.id === current) ? current : projects[0]?.id ?? null)
    }).catch(error => { if (!controller.signal.aborted) setError(message(error)) })
      .finally(() => { if (!controller.signal.aborted) setLoadingProjects(false) })
    return () => controller.abort()
  }, [workspaceId, revision])

  useEffect(() => {
    setFilters({ q: '', status: '', priority: '', assignee: '' }); setSearchText(''); setCursors([{}]); setPage(null)
  }, [projectId])

  useEffect(() => {
    const controller = new AbortController()
    setIssues([])
    if (projectId === null) { setLoadingIssues(false); return }
    setLoadingIssues(true)
    const params = new URLSearchParams({ limit: '20', ...cursors[cursors.length - 1] })
    for (const key of ['q', 'status', 'priority'] as const) if (filters[key]) params.set(key, filters[key])
    if (filters.assignee === 'unassigned') params.set('unassigned', 'true')
    else if (filters.assignee) params.set('assignee_id', filters.assignee)
    request<IssuePage>(`/projects/${projectId}/issues?${params}`, { signal: controller.signal })
      .then(page => { if (!controller.signal.aborted) { setIssues(page.items); setPage(page) } })
      .catch(error => { if (!controller.signal.aborted) setError(message(error)) })
      .finally(() => { if (!controller.signal.aborted) setLoadingIssues(false) })
    return () => controller.abort()
  }, [projectId, revision, filters, cursors])

  const project = projects.find(item => item.id === projectId)
  const completed = page?.done ?? 0
  function filter(key: 'status' | 'priority' | 'assignee', value: string) {
    setFilters(current => ({ ...current, [key]: value })); setCursors([{}]); setError('')
  }
  async function loadActivity(before?: number) {
    setActivityError('')
    try {
      const page = await request<Page<Activity>>(`/projects/${projectId}/activity${before ? `?before_id=${before}` : ''}`)
      setActivity(items => before ? [...items, ...page.items] : page.items); setActivityCursor(page.next_before_id)
      setModal({ kind: 'activity' })
    } catch (error) { setActivityError(message(error)); if (!before) setError(message(error)) }
  }

  function changed(text: string) {
    setModal(null)
    setNotice(text)
    setRevision(value => value + 1)
  }

  function switchWorkspace(id: number) {
    setWorkspaceId(id)
    setProjects([])
    setProjectId(null)
    setIssues([])
    setModal(null)
    setError('')
    setNotice('')
  }

  async function saveWorkspace(data: FormData) {
    if (modal?.kind !== 'workspace') return
    const existing = modal.workspace
    const saved = await request<Workspace>(existing ? `/workspaces/${existing.id}` : '/workspaces', {
      method: existing ? 'PUT' : 'POST', headers: existing ? versionHeaders(existing.version) : {}, body: JSON.stringify({ name: data.get('name') }),
    })
    switchWorkspace(saved.id)
    changed(existing ? 'Workspace renamed.' : 'Workspace created.')
  }

  async function logout() {
    setLoggingOut(true)
    try { await onLogout() }
    catch (error) { setError(message(error)) }
    finally { setLoggingOut(false) }
  }

  async function saveProject(data: FormData) {
    if (modal?.kind !== 'project') return
    const existing = modal.project
    const saved = await request<Project>(existing ? `/projects/${existing.id}` : `/workspaces/${workspaceId}/projects`, {
      method: existing ? 'PUT' : 'POST',
      headers: existing ? versionHeaders(existing.version) : {},
      body: JSON.stringify({ name: data.get('name'), description: data.get('description') }),
    })
    setProjectId(saved.id)
    changed(existing ? 'Project updated.' : 'Project created.')
  }

  async function saveIssue(data: FormData) {
    if (modal?.kind !== 'issue' || projectId === null) return
    const existing = modal.issue
    const body = JSON.stringify({ title: data.get('title'), description: data.get('description'), status: data.get('status'), priority: data.get('priority'), assignee_id: data.get('assignee_id') ? Number(data.get('assignee_id')) : null })
    await request<Issue>(`/projects/${projectId}/issues${existing ? `/${existing.id}` : ''}`, {
      method: existing ? 'PUT' : 'POST', headers: existing ? versionHeaders(existing.version) : creationHeaders(issueAttempt, body), body,
    })
    issueAttempt.current = null
    if (!existing) setCursors([{}])
    changed(existing ? 'Issue updated.' : 'Issue created.')
  }

  async function reloadRecord() {
    if (modal?.kind === 'issue' || modal?.kind === 'delete-issue') {
      const issue = modal.issue
      if (issue) setModal({ ...modal, issue: await request<Issue>(`/projects/${issue.project_id}/issues/${issue.id}`) })
    } else if (modal?.kind === 'project' || modal?.kind === 'delete-project') {
      if (modal.project) setModal({ ...modal, project: await request<Project>(`/projects/${modal.project.id}`) })
    } else if (modal?.kind === 'workspace' && modal.workspace) {
      setModal({ ...modal, workspace: await request<Workspace>(`/workspaces/${modal.workspace.id}`) })
    }
  }

  async function remove() {
    if (modal?.kind === 'delete-project') {
      await request(`/projects/${modal.project.id}`, { method: 'DELETE', headers: versionHeaders(modal.project.version) })
      changed('Project deleted.')
    } else if (modal?.kind === 'delete-issue') {
      await request(`/projects/${modal.issue.project_id}/issues/${modal.issue.id}`, { method: 'DELETE', headers: versionHeaders(modal.issue.version) })
      changed('Issue deleted.')
    }
  }

  return <div className="app-shell">
    <aside className="sidebar" aria-label="Workspace navigation">
      <a className="brand" href="/" aria-label="Issue Tracker home"><span className="brand-mark">it</span><span>Issue Tracker</span></a>
      <div className="workspace-controls">
        <label>Workspace<select aria-label="Select workspace" value={workspaceId ?? ''} onChange={event => switchWorkspace(Number(event.target.value))} disabled={loadingWorkspaces || !workspaces.length}>
          {!workspaces.length && <option value="">No workspaces yet</option>}
          {workspaces.map(item => <option key={item.id} value={item.id}>{item.name} ({item.role})</option>)}
        </select></label>
        <div className="workspace-buttons"><button className="text-button" onClick={() => setModal({ kind: 'workspace' })}>+ New workspace</button>
          <button className="text-button" onClick={() => setModal({ kind: 'join' })}>Join workspace</button>
          {isOwner && <button className="text-button" onClick={() => setModal({ kind: 'workspace', workspace })}>Rename</button>}
          {workspace && <button className="text-button" onClick={() => setModal({ kind: 'members' })}>Members ({members.length})</button>}
          <button className="text-button" onClick={() => setModal({ kind: 'notifications' })}>Notifications</button>
          {isOwner && <button className="text-button" onClick={() => setModal({ kind: 'delivery' })}>Notification delivery</button>}
        </div>
      </div>
      <div className="sidebar-heading"><h2>Projects <span>{projects.length}</span></h2>{isOwner && <button className="icon-button" aria-label="Create project" onClick={() => setModal({ kind: 'project' })}>+</button>}</div>
      <nav aria-label="Projects">
        {loadingProjects && !projects.length ? <p className="muted small">Loading projects…</p> : projects.map(item =>
          <button key={item.id} className={`project-link ${projectId === item.id ? 'selected' : ''}`} aria-current={projectId === item.id ? 'page' : undefined}
            onClick={() => { setProjectId(item.id); setNotice(''); setError('') }}><span className="project-icon">◇</span><span>{item.name}</span></button>)}
        {!loadingProjects && !projects.length && <p className="muted small">Your projects will appear here.</p>}
      </nav>
      <div className="account-controls"><button className="text-button" onClick={() => setModal({ kind: 'recovery' })}>Recovery code</button><span>Signed in as <strong>{auth.user.username}</strong></span><button className="button secondary" disabled={loggingOut} onClick={logout}>{loggingOut ? 'Signing out…' : 'Sign out'}</button></div>
    </aside>

    <main>
      <header className="topbar"><span>{workspaceName} <span className="breadcrumb-separator">/</span> <strong>{project?.name ?? 'Projects'}</strong></span><span className="local-label">{workspace?.role ?? 'LOCAL WORKSPACE'}</span></header>
      <div className="content">
        {error && <div className="error-banner" role="alert"><span>{error}</span><button className="button secondary" onClick={() => setRevision(value => value + 1)}>Retry</button></div>}
        <p className="sr-only" role="status">{notice}</p>
        {loadingWorkspaces && !workspaces.length ? <div className="empty-state"><p>Loading workspaces…</p></div> : !workspace ?
          <section className="empty-state welcome"><span className="empty-symbol">◇</span><h1>Your space to work.</h1><p>Create a private workspace to organize your projects.</p><button className="button primary" onClick={() => setModal({ kind: 'workspace' })}>+ Create your first workspace</button></section>
          : loadingProjects ? <div className="empty-state"><p>Opening your workspace…</p></div> : !project ?
          <section className="empty-state welcome"><span className="empty-symbol">◇</span><p className="eyebrow">A LITTLE STRUCTURE. A CLEARER DAY.</p><h1>Good work starts<br />with a project.</h1><p>{isOwner ? 'Create a project to bring your tasks, ideas, and next steps into one place.' : 'A workspace owner can create the first project.'}</p>{isOwner && <button className="button primary" onClick={() => setModal({ kind: 'project' })}>+ Create your first project</button>}</section>
          : <>
            <section className="project-header"><div><p className="eyebrow">PROJECT OVERVIEW</p><h1>{project.name}</h1><p className="project-description">{project.description || 'A space to organize what comes next.'}</p></div>{isOwner && <div className="project-actions"><button className="button secondary" onClick={() => setModal({ kind: 'project', project })}>Edit project</button><button className="icon-button" aria-label="Delete project" title="Delete project" onClick={() => setModal({ kind: 'delete-project', project })}>×</button></div>}</section>
            <button className="button secondary" onClick={async () => { setError(''); try { await loadActivity() } catch (error) { setError(message(error)) } }}>Project activity</button>
            <section className="summary" aria-label="Filtered issue summary">
              <div><span className="muted">Matching issues</span><strong>{loadingIssues ? '—' : page?.total ?? 0}</strong></div>
              <div><span className="muted">In progress</span><strong>{loadingIssues ? '—' : page?.in_progress ?? 0}</strong></div>
              <div><span className="muted">Completed</span><strong>{loadingIssues ? '—' : completed}<small> / {loadingIssues ? '—' : page?.total ?? 0}</small></strong></div>
            </section>
            <section className="issues-section" aria-labelledby="issues-heading">
              <div className="section-heading"><div><h2 id="issues-heading">Issues <span className="count">{page?.total ?? 0}</span></h2><p className="muted">One place for the work ahead.</p></div><div className="workspace-buttons"><button className="button secondary" aria-pressed={view === 'list'} onClick={() => setView('list')}>List view</button><button className="button secondary" aria-pressed={view === 'board'} onClick={() => setView('board')}>Board view</button><button className="button primary" onClick={() => setModal({ kind: 'issue' })}>+ New issue</button></div></div>
              <form className="issue-filters" aria-label="Issue filters" onSubmit={event => { event.preventDefault(); setFilters(current => ({ ...current, q: searchText.trim() })); setCursors([{}]); setError('') }}>
                <label>Search issues<input maxLength={200} value={searchText} onChange={event => setSearchText(event.target.value)} placeholder="Title or description" /></label><button className="button secondary">Search</button>
                <label>Filter status<select value={filters.status} onChange={event => filter('status', event.target.value)}><option value="">All statuses</option>{Object.entries(statusLabels).map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
                <label>Filter priority<select value={filters.priority} onChange={event => filter('priority', event.target.value)}><option value="">All priorities</option>{['low', 'medium', 'high'].map(value => <option key={value}>{value}</option>)}</select></label>
                <label>Filter assignee<select value={filters.assignee} onChange={event => filter('assignee', event.target.value)}><option value="">Anyone</option><option value="unassigned">Unassigned</option>{members.map(member => <option key={member.user_id} value={member.user_id}>{member.username}</option>)}</select></label>
              </form>
              <p className="muted small">{page?.total ?? 0} matching issues. {view === 'board' ? 'Board shows this page of results.' : 'Newest first.'}</p>
              {loadingIssues ? <div className="empty-state compact"><p>Loading issues…</p></div> : !issues.length ?
                <div className="empty-state compact"><span className="empty-symbol">≡</span><h3>{filters.q || filters.status || filters.priority || filters.assignee || cursors.length > 1 ? 'No matching issues on this page.' : 'A clean slate.'}</h3><p>Change your filters or create an issue.</p><button className="button secondary" onClick={() => setModal({ kind: 'issue' })}>Create an issue</button></div>
                : view === 'board' ? <div className="board">{(Object.keys(statusLabels) as Issue['status'][]).map(status => <section className="board-column" key={status} aria-label={`${statusLabels[status]} column`}><h3>{statusLabels[status]}</h3>{issues.filter(issue => issue.status === status).map(issue => <article className="board-card" key={issue.id}><button className="issue-main" aria-label={`Open issue ${issue.title}`} onClick={() => setModal({ kind: 'issue', issue })}><span className="issue-copy"><span>ISS-{issue.id} / {issue.priority}</span><strong>{issue.title}</strong><span>{members.find(member => member.user_id === issue.assignee_id)?.username ?? 'Unassigned'}</span></span></button><label>Move {issue.title}<select value={issue.status} onChange={async event => {
                    const status = event.target.value
                    setError('')
                    try { await request(`/projects/${issue.project_id}/issues/${issue.id}`, { method: 'PUT', headers: versionHeaders(issue.version), body: JSON.stringify({ title: issue.title, description: issue.description, priority: issue.priority, assignee_id: issue.assignee_id ?? null, status }) }); setRevision(value => value + 1) } catch (error) { setError(message(error)) }
                  }}>{Object.entries(statusLabels).map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label></article>)}</section>)}</div>
                : <ul className="issue-list">{issues.map(issue => <li key={issue.id}>
                  <button className="issue-main" onClick={() => setModal({ kind: 'issue', issue })} aria-label={`Open issue ${issue.title}`}>
                    <span className={`status-icon ${issue.status}`} aria-hidden="true">{issue.status === 'done' ? '✓' : issue.status === 'in_progress' ? '◐' : '○'}</span>
                    <span className="issue-copy"><span className="issue-id">ISS-{issue.id}</span><strong>{issue.title}</strong></span>
                    <span className="issue-meta"><span className={`status-badge ${issue.status}`}>{statusLabels[issue.status]}</span>
                    <span className={`priority ${issue.priority}`}>{issue.priority}</span><span className="assignee">{members.find(member => member.user_id === issue.assignee_id)?.username ?? 'Unassigned'}</span></span>
                  </button>
                  <button className="icon-button delete-issue" aria-label={`Delete issue ${issue.title}`} onClick={() => setModal({ kind: 'delete-issue', issue })}>×</button>
                </li>)}</ul>}
              <nav className="pagination" aria-label="Issue pages"><button className="button secondary" disabled={loadingIssues || cursors.length <= 1} onClick={() => setCursors(current => current.slice(0, -1))}>Previous page</button><span>Page {cursors.length}</span><button className="button secondary" disabled={loadingIssues || !page?.next_before_id} onClick={() => { if (page?.next_before_id) setCursors(current => [...current, { before_id: String(page.next_before_id), through_id: String(page.through_id) }]) }}>Next page</button><button className="text-button" onClick={() => { setCursors([{}]); setRevision(value => value + 1) }}>Refresh results</button></nav>
            </section>
          </>}
        <footer className="page-footer">A focused space for the work that matters.<span>Issue Tracker · v0.4</span></footer>
      </div>
    </main>

    {modal?.kind === 'recovery' && <Recovery request={request} onClose={() => setModal(null)} />}
    {modal?.kind === 'notifications' && <Notifications request={request} onClose={() => setModal(null)} onOpen={async item => {
      if (!item.project_id || !item.issue_id) return
      const issue = await request<Issue>(`/projects/${item.project_id}/issues/${item.issue_id}`)
      if (item.workspace_id !== workspaceId) switchWorkspace(item.workspace_id)
      setProjectId(item.project_id); setModal({ kind: 'issue', issue })
    }} />}
    {modal?.kind === 'delivery' && workspace && <Delivery workspaceId={workspace.id} request={request} onClose={() => setModal(null)} />}
    {modal?.kind === 'workspace' && <Editor key={modal.workspace?.version ?? 'new'} onReload={reloadRecord} title={modal.workspace ? 'Rename workspace' : 'Create workspace'} submitLabel={modal.workspace ? 'Save changes' : 'Create workspace'} onClose={() => setModal(null)} onSubmit={saveWorkspace}>
      <label>Workspace name<input name="name" required maxLength={80} defaultValue={modal.workspace?.name} placeholder="e.g. Product team" /></label>
      <p className="muted small">{modal.workspace ? 'Only owners can rename this workspace.' : 'You will be the owner and can invite members.'}</p>
    </Editor>}
    {modal?.kind === 'members' && workspace && <Team workspace={workspace} members={members} request={request} onClose={() => setModal(null)} onChanged={() => changed('Membership updated.')} />}
    {modal?.kind === 'join' && <Editor title="Join workspace" submitLabel="Join workspace" onClose={() => setModal(null)} onSubmit={async data => {
      const saved = await request<Workspace>('/invitations/accept', { method: 'POST', body: JSON.stringify({ token: data.get('token') }) }); switchWorkspace(saved.id); changed('Invitation accepted.')
    }}><label>Invitation code<input name="token" required minLength={43} maxLength={43} autoComplete="off" /></label><p>Sign in with the username the owner invited.</p></Editor>}
    {modal?.kind === 'activity' && <Editor title="Project activity" submitLabel="Done" onClose={() => setModal(null)} onSubmit={async () => setModal(null)}><History items={activity} />{activityError && <p role="alert">{activityError}</p>}{activityCursor && <button type="button" className="button secondary" onClick={() => loadActivity(activityCursor)}>Load older activity</button>}{!activity.length && <p>No activity yet.</p>}</Editor>}
    {modal?.kind === 'project' && <Editor key={modal.project?.version ?? 'new'} onReload={reloadRecord} title={modal.project ? 'Edit project' : 'Create project'} submitLabel={modal.project ? 'Save changes' : 'Create project'} onClose={() => setModal(null)} onSubmit={saveProject}>
      <label>Project name<input name="name" required maxLength={80} defaultValue={modal.project?.name} placeholder="e.g. Website launch" /></label>
      <label>Description <span className="muted">(optional)</span><textarea name="description" maxLength={5000} defaultValue={modal.project?.description} placeholder="What is this project about?" rows={3} /></label>
    </Editor>}
    {modal?.kind === 'issue' && <Editor key={modal.issue?.version ?? 'new'} onReload={reloadRecord} title={modal.issue ? `Edit issue ISS-${modal.issue.id}` : 'Create issue'} submitLabel={modal.issue ? 'Save changes' : 'Create issue'} onClose={() => setModal(null)} onSubmit={saveIssue} afterForm={modal.issue && <Discussion projectId={modal.issue.project_id} issueId={modal.issue.id} userId={auth.user.id} request={request} />}>
      <label>Issue title<input name="title" required maxLength={160} defaultValue={modal.issue?.title} placeholder="What needs to happen?" /></label>
      <label>Description <span className="muted">(optional)</span><textarea name="description" maxLength={5000} defaultValue={modal.issue?.description} placeholder="Add context, steps, or an expected outcome." rows={5} /></label>
      <div className="form-columns"><label>Status<select name="status" defaultValue={modal.issue?.status ?? 'todo'}><option value="todo">To do</option><option value="in_progress">In progress</option><option value="done">Done</option></select></label><label>Priority<select name="priority" defaultValue={modal.issue?.priority ?? 'medium'}><option value="low">Low</option><option value="medium">Medium</option><option value="high">High</option></select></label></div>
      <label>Assignee<select name="assignee_id" defaultValue={modal.issue?.assignee_id ?? ''}><option value="">Unassigned</option>{members.map(member => <option key={member.user_id} value={member.user_id}>{member.username}</option>)}</select></label>
      {modal.issue && <p className="muted small">Created {new Date(modal.issue.created_at).toLocaleString()}<br />Updated {new Date(modal.issue.updated_at).toLocaleString()}</p>}
    </Editor>}
    {(modal?.kind === 'delete-project' || modal?.kind === 'delete-issue') && <Editor key={modal.kind === 'delete-project' ? modal.project.version : modal.issue.version} onReload={reloadRecord} title={modal.kind === 'delete-project' ? 'Delete project?' : 'Delete issue?'} submitLabel="Delete" destructive onClose={() => setModal(null)} onSubmit={remove}>
      <p className="delete-description">Delete <strong>{modal.kind === 'delete-project' ? modal.project.name : modal.issue.title}</strong>? This cannot be undone.</p>
      {modal.kind === 'delete-project' && <p className="muted small">The project must have no issues before it can be deleted.</p>}
    </Editor>}
  </div>
}
