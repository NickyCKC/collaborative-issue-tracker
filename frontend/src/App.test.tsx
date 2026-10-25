import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, expect, test, vi } from 'vitest'
import App from './App'

const project = { id: 1, version: 1, workspace_id: 1, name: 'Website launch', description: 'Launch checklist', created_at: '2026-10-24T00:00:00Z' }
const issue = { id: 7, version: 1, project_id: 1, title: 'Fix checkout', description: 'Steps', status: 'todo', priority: 'high', assignee_id: null as number | null, created_at: '2026-10-24T00:00:00Z', updated_at: '2026-10-24T00:00:00Z' }
let projects: typeof project[]
let issues: typeof issue[]
let failSave: boolean
const auth = { user: { id: 1, username: 'test_owner' }, csrf_token: 'test-csrf-token', expires_at: '2099-01-01T00:00:00Z' }
let signedIn: boolean
let workspaces: { id: number; version: number; name: string; role: 'owner' | 'member' }[]
let expireIssueRequest: boolean
let failLogin: boolean

beforeEach(() => {
  projects = [project]
  issues = [issue]
  failSave = false
  signedIn = true
  expireIssueRequest = false
  failLogin = false
  workspaces = [{ id: 1, version: 1, name: 'Test workspace', role: 'owner' }]
  vi.stubGlobal('fetch', vi.fn(async (url: string, options?: RequestInit) => {
    const method = options?.method ?? 'GET'
    const params = new URLSearchParams(url.split('?')[1]); url = url.split('?')[0]
    if (url === '/api/auth/me') return signedIn ? Response.json(auth) : Response.json({ detail: 'Sign in to continue.' }, { status: 401 })
    if (url === '/api/auth/login' && failLogin) return Response.json({ detail: 'Incorrect username or password.' }, { status: 401 })
    if (url === '/api/auth/login' || url === '/api/auth/register') { signedIn = true; return Response.json(auth, { status: url.endsWith('register') ? 201 : 200 }) }
    if (url === '/api/auth/logout') { signedIn = false; return new Response(null, { status: 204 }) }
    if (method === 'POST' && failSave) return new Response(JSON.stringify({ detail: 'Database temporarily unavailable.' }), { status: 503 })
    if (url === '/api/workspaces' && method === 'POST') {
      const saved = { id: 2, version: 1, name: JSON.parse(String(options?.body)).name, role: 'owner' as const }
      workspaces = [...workspaces, saved]
      return Response.json(saved, { status: 201 })
    }
    if (url === '/api/workspaces') return Response.json(workspaces)
    if (url === '/api/workspaces/1' && method === 'PUT') {
      workspaces = [{ ...workspaces[0], name: JSON.parse(String(options?.body)).name }]
      return Response.json(workspaces[0])
    }
    if (url.endsWith('/members')) return Response.json([{ user_id: 1, username: 'test_owner', role: workspaces[0]?.role ?? 'owner' }])
    if (url === '/api/workspaces/2/projects') return Response.json([{ ...project, id: 2, workspace_id: 2, name: 'API work' }])
    if (url === '/api/projects/2/issues') return Response.json({ items: [], total: 0, done: 0, in_progress: 0, through_id: 0, next_before_id: null })
    if (url === '/api/projects/1/issues' && expireIssueRequest) return Response.json({ detail: 'Sign in to continue.' }, { status: 401 })
    if (url === '/api/workspaces/1/projects' && method === 'POST') {
      const saved = { ...project, ...JSON.parse(String(options?.body)) }
      projects = [saved]
      return Response.json(saved, { status: 201 })
    }
    if (url === '/api/workspaces/1/projects') return Response.json(projects)
    if (url === '/api/projects/1' && method === 'PUT') {
      projects = [{ ...project, ...JSON.parse(String(options?.body)) }]
      return Response.json(projects[0])
    }
    if (url === '/api/projects/1' && method === 'DELETE') {
      if (issues.length) return Response.json({ detail: "Delete the project's issues before deleting the project." }, { status: 409 })
      projects = []
      return new Response(null, { status: 204 })
    }
    if (url.endsWith('/invitations')) return Response.json([])
    if (url.endsWith('/activity') || url.endsWith('/comments')) return Response.json({ items: [], next_before_id: null })
    if (url === '/api/projects/1/issues/7' && method === 'GET') return Response.json(issues.find(item => item.id === 7))
    if (method === 'PUT') {
      issues = [{ ...issues[0], ...JSON.parse(String(options?.body)), version: issues[0].version + 1 }]
      return Response.json(issues[0])
    }
    if (method === 'POST') {
      const saved = { ...issue, ...JSON.parse(String(options?.body)) }
      issues = [saved]
      return Response.json(saved, { status: 201 })
    }
    if (method === 'DELETE') { issues = []; return new Response(null, { status: 204 }) }
    let matching = issues.filter(issue => (!params.get('q') || issue.title.toLowerCase().includes(params.get('q')!.toLowerCase())) && (!params.get('status') || issue.status === params.get('status')) && (!params.get('priority') || issue.priority === params.get('priority')))
    const through = Number(params.get('through_id') ?? Math.max(0, ...matching.map(issue => issue.id)))
    matching = matching.filter(issue => issue.id <= through).sort((a, b) => b.id - a.id)
    const rows = matching.filter(issue => !params.get('before_id') || issue.id < Number(params.get('before_id'))).slice(0, 20)
    return Response.json({ items: rows, total: matching.length, done: matching.filter(issue => issue.status === 'done').length, in_progress: matching.filter(issue => issue.status === 'in_progress').length, through_id: through, next_before_id: matching.some(issue => issue.id < (rows.at(-1)?.id ?? 0)) ? rows.at(-1)?.id : null })
  }))
})

test('opens the project and its issues', async () => {
  render(<App />)
  expect(await screen.findByRole('heading', { name: project.name })).toBeVisible()
  expect(await screen.findByRole('button', { name: 'Open issue Fix checkout' })).toBeVisible()
})

test('creates the first project from the empty workspace', async () => {
  projects = []
  issues = []
  const user = userEvent.setup()
  render(<App />)
  await user.click(await screen.findByRole('button', { name: /Create your first project/ }))
  const dialog = screen.getByRole('dialog')
  await user.type(within(dialog).getByRole('textbox', { name: 'Project name' }), 'Release plan')
  await user.click(within(dialog).getByRole('button', { name: 'Create project' }))
  expect(await screen.findByRole('heading', { name: 'Release plan' })).toBeVisible()
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
})

test('creates an issue with selected status and priority', async () => {
  issues = []
  const user = userEvent.setup()
  render(<App />)
  await user.click(await screen.findByRole('button', { name: '+ New issue' }))
  const dialog = screen.getByRole('dialog')
  await user.type(within(dialog).getByRole('textbox', { name: 'Issue title' }), 'Write release notes')
  await user.selectOptions(within(dialog).getByLabelText('Status'), 'in_progress')
  await user.selectOptions(within(dialog).getByLabelText('Priority'), 'low')
  await user.click(within(dialog).getByRole('button', { name: 'Create issue' }))
  expect(await screen.findByRole('button', { name: 'Open issue Write release notes' })).toBeVisible()
  expect(issues[0]).toMatchObject({ status: 'in_progress', priority: 'low' })
})

test('keeps the editor and entered text when saving fails', async () => {
  failSave = true
  const user = userEvent.setup()
  render(<App />)
  await user.click(await screen.findByRole('button', { name: '+ New issue' }))
  await user.type(screen.getByRole('textbox', { name: 'Issue title' }), 'Do not lose this')
  await user.click(screen.getByRole('button', { name: 'Create issue' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('Database temporarily unavailable.')
  expect(screen.getByRole('textbox', { name: 'Issue title' })).toHaveValue('Do not lose this')
})

test('edits an issue and requires confirmation before deleting it', async () => {
  const user = userEvent.setup()
  render(<App />)
  await user.click(await screen.findByRole('button', { name: 'Open issue Fix checkout' }))
  await user.selectOptions(screen.getByLabelText('Status'), 'done')
  await user.click(screen.getByRole('button', { name: 'Save changes' }))
  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
  expect(issues[0].status).toBe('done')
  await user.click(await screen.findByRole('button', { name: 'Delete issue Fix checkout' }))
  expect(issues).toHaveLength(1)
  await user.click(screen.getByRole('button', { name: 'Delete' }))
  expect(await screen.findByRole('heading', { name: 'A clean slate.' })).toBeVisible()
})

test('shows a retry action if the backend is unavailable', async () => {
  vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new Error('Cannot connect to API')))
  render(<App />)
  expect(await screen.findByRole('alert')).toHaveTextContent('Cannot connect to API')
  expect(screen.getByRole('button', { name: 'Retry' })).toBeVisible()
})

test('edits the project and shows the updated description', async () => {
  const user = userEvent.setup()
  render(<App />)
  await user.click(await screen.findByRole('button', { name: 'Edit project' }))
  const description = screen.getByRole('textbox', { name: /Description/ })
  await user.clear(description)
  await user.type(description, 'Updated launch checklist')
  await user.click(screen.getByRole('button', { name: 'Save changes' }))
  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
  expect(await screen.findByText('Updated launch checklist')).toBeVisible()
})

test('explains why a nonempty project cannot be deleted, then allows empty-project deletion', async () => {
  const user = userEvent.setup()
  render(<App />)
  await user.click(await screen.findByRole('button', { name: 'Delete project' }))
  await user.click(screen.getByRole('button', { name: 'Delete' }))
  expect(await screen.findByRole('alert')).toHaveTextContent("Delete the project's issues before deleting the project.")
  expect(projects).toHaveLength(1)
  issues = []
  await user.click(screen.getByRole('button', { name: 'Delete' }))
  expect(await screen.findByRole('button', { name: /Create your first project/ })).toBeVisible()
})

test('signs in and sends the CSRF header on subsequent writes', async () => {
  signedIn = false
  const user = userEvent.setup()
  render(<App />)
  await user.type(await screen.findByLabelText('Username'), 'test_owner')
  await user.type(screen.getByLabelText('Password'), 'local-test-password')
  await user.click(screen.getByRole('button', { name: 'Sign in' }))
  await user.click(await screen.findByRole('button', { name: 'Edit project' }))
  await user.click(screen.getByRole('button', { name: 'Save changes' }))
  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
  const writes = vi.mocked(fetch).mock.calls.filter(([, options]) => options?.method === 'PUT')
  expect(writes[0][1]?.headers).toMatchObject({ 'X-CSRF-Token': auth.csrf_token })
})

test('registers a new account and shows the empty workspace state', async () => {
  signedIn = false
  workspaces = []
  const user = userEvent.setup()
  render(<App />)
  await user.click(await screen.findByRole('button', { name: 'New here? Create an account' }))
  await user.type(screen.getByLabelText('Username'), 'new_user')
  await user.type(screen.getByLabelText('Password'), 'local-test-password')
  await user.click(screen.getByRole('button', { name: 'Create account' }))
  expect(await screen.findByRole('button', { name: /Create your first workspace/ })).toBeVisible()
})

test('signs out and removes the previous workspace content', async () => {
  const user = userEvent.setup()
  render(<App />)
  await screen.findByRole('button', { name: 'Open issue Fix checkout' })
  await user.click(screen.getByRole('button', { name: 'Sign out' }))
  expect(await screen.findByRole('heading', { name: 'Welcome back.' })).toBeVisible()
  expect(screen.queryByText('Fix checkout')).not.toBeInTheDocument()
  expect(screen.getByRole('status')).toHaveTextContent('You have signed out.')
})

test('members can work on issues but do not see owner controls', async () => {
  workspaces[0].role = 'member'
  render(<App />)
  expect(await screen.findByRole('button', { name: 'Open issue Fix checkout' })).toBeVisible()
  expect(screen.getByRole('button', { name: '+ New issue' })).toBeVisible()
  expect(screen.queryByRole('button', { name: 'Edit project' })).not.toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Delete project' })).not.toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Create project' })).not.toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Rename' })).not.toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Notification delivery' })).not.toBeInTheDocument()
})

test('switches workspace without retaining the previous project or issues', async () => {
  workspaces.push({ id: 2, version: 1, name: 'Second workspace', role: 'owner' })
  const user = userEvent.setup()
  render(<App />)
  await screen.findByRole('button', { name: 'Open issue Fix checkout' })
  await user.selectOptions(screen.getByRole('combobox', { name: 'Select workspace' }), '2')
  expect(await screen.findByRole('heading', { name: 'API work' })).toBeVisible()
  expect(screen.queryByText('Fix checkout')).not.toBeInTheDocument()
  expect(screen.queryByRole('heading', { name: 'Website launch' })).not.toBeInTheDocument()
})

test('creates a workspace and switches to it', async () => {
  workspaces = []
  const user = userEvent.setup()
  render(<App />)
  await user.click(await screen.findByRole('button', { name: /Create your first workspace/ }))
  await user.type(screen.getByLabelText('Workspace name'), 'Second workspace')
  await user.click(screen.getByRole('button', { name: 'Create workspace' }))
  expect(await screen.findByRole('heading', { name: 'API work' })).toBeVisible()
  expect(screen.getByRole('combobox', { name: 'Select workspace' })).toHaveValue('2')
})

test('renames a workspace and displays its members', async () => {
  const user = userEvent.setup()
  render(<App />)
  await user.click(await screen.findByRole('button', { name: 'Rename' }))
  const input = screen.getByLabelText('Workspace name')
  await user.clear(input)
  await user.type(input, 'Renamed team')
  await user.click(screen.getByRole('button', { name: 'Save changes' }))
  await waitFor(() => expect(screen.getByRole('combobox', { name: 'Select workspace' })).toHaveTextContent('Renamed team'))
  await user.click(await screen.findByRole('button', { name: 'Members (1)' }))
  expect(within(screen.getByRole('dialog')).getByText('test_owner')).toBeVisible()
})

test('expired sessions return to sign in without retaining workspace data', async () => {
  expireIssueRequest = true
  render(<App />)
  expect(await screen.findByRole('heading', { name: 'Welcome back.' })).toBeVisible()
  expect(screen.getByRole('status')).toHaveTextContent('Your session expired. Sign in again.')
  expect(screen.queryByRole('heading', { name: 'Website launch' })).not.toBeInTheDocument()
})

test('incorrect credentials keep the sign-in form visible', async () => {
  signedIn = false
  failLogin = true
  const user = userEvent.setup()
  render(<App />)
  await user.type(await screen.findByLabelText('Username'), 'test_owner')
  await user.type(screen.getByLabelText('Password'), 'incorrect-password')
  await user.click(screen.getByRole('button', { name: 'Sign in' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('Incorrect username or password.')
  expect(screen.getByLabelText('Username')).toHaveValue('test_owner')
})


test('assigns an issue and keeps the assignment when moving it on the board', async () => {
  const user = userEvent.setup()
  render(<App />)
  await user.click(await screen.findByRole('button', { name: 'Open issue Fix checkout' }))
  await user.selectOptions(screen.getByLabelText('Assignee'), '1')
  await user.click(screen.getByRole('button', { name: 'Save changes' }))
  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
  expect(issues[0].assignee_id).toBe(1)
  await user.click(screen.getByRole('button', { name: 'Board view' }))
  await user.selectOptions(await screen.findByLabelText('Move Fix checkout'), 'done')
  await waitFor(() => expect(issues[0]).toMatchObject({ assignee_id: 1, status: 'done', priority: 'high', title: 'Fix checkout', description: 'Steps' }))
  expect(await within(screen.getByRole('region', { name: 'Done column' })).findByRole('button', { name: 'Open issue Fix checkout' })).toBeVisible()
  await user.click(screen.getByRole('button', { name: 'List view' }))
  expect(await within(screen.getByRole('button', { name: 'Open issue Fix checkout' })).findByText('Done')).toBeVisible()
})

test('joins a workspace from an account without existing workspaces', async () => {
  workspaces = []
  const original = vi.mocked(fetch).getMockImplementation()!
  vi.mocked(fetch).mockImplementation(async (input, options) => {
    if (String(input) === '/api/invitations/accept') {
      workspaces = [{ id: 2, version: 1, name: 'Invited team', role: 'member' }]
      return Response.json(workspaces[0])
    }
    return original(input, options)
  })
  const user = userEvent.setup()
  render(<App />)
  await user.click(await screen.findByRole('button', { name: 'Join workspace' }))
  await user.type(screen.getByLabelText('Invitation code'), 'a'.repeat(43))
  await user.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Join workspace' }))
  expect(await screen.findByRole('heading', { name: 'API work' })).toBeVisible()
  expect(screen.queryByRole('button', { name: 'Edit project' })).not.toBeInTheDocument()
})


test('failed board move keeps the issue in its original column', async () => {
  const original = vi.mocked(fetch).getMockImplementation()!
  vi.mocked(fetch).mockImplementation(async (input, options) => options?.method === 'PUT' ? Response.json({ detail: 'Unable to move issue.' }, { status: 503 }) : original(input, options))
  const user = userEvent.setup()
  render(<App />)
  await user.click(await screen.findByRole('button', { name: 'Board view' }))
  await user.selectOptions(await screen.findByLabelText('Move Fix checkout'), 'done')
  expect(await screen.findByRole('alert')).toHaveTextContent('Unable to move issue.')
  expect(within(screen.getByRole('region', { name: 'To do column' })).getByRole('button', { name: 'Open issue Fix checkout' })).toBeVisible()
  expect(issues[0].status).toBe('todo')
})


test('search and status filters reset cursor pages and board uses filtered results', async () => {
  issues = Array.from({ length: 24 }, (_, index) => ({ ...issue, id: index + 1, title: index < 2 ? `Checkout ${index}` : `Task ${index}`, status: index % 2 ? 'done' : 'todo' }))
  const user = userEvent.setup()
  render(<App />)
  await user.click(await screen.findByRole('button', { name: 'Next page' }))
  expect(await screen.findByText('Page 2')).toBeVisible()
  await user.type(screen.getByLabelText('Search issues'), 'checkout')
  await user.click(screen.getByRole('button', { name: 'Search' }))
  expect(await screen.findByText('Page 1')).toBeVisible()
  expect(await screen.findByRole('button', { name: 'Open issue Checkout 0' })).toBeVisible()
  expect(screen.queryByRole('button', { name: 'Open issue Task 23' })).not.toBeInTheDocument()
  await user.selectOptions(screen.getByLabelText('Filter status'), 'done')
  await waitFor(() => expect(screen.queryByRole('button', { name: 'Open issue Checkout 0' })).not.toBeInTheDocument())
  await user.click(screen.getByRole('button', { name: 'Board view' }))
  expect(await within(screen.getByRole('region', { name: 'Done column' })).findByRole('button', { name: 'Open issue Checkout 1' })).toBeVisible()
  expect(screen.getByText(/Board shows this page/)).toBeVisible()
  expect(screen.getByRole('button', { name: 'Next page' })).toBeDisabled()
})


test('stale edits keep the draft until explicitly reloading the latest record', async () => {
  const original = vi.mocked(fetch).getMockImplementation()!
  let conflict = true
  const headers: HeadersInit[] = []
  vi.mocked(fetch).mockImplementation(async (input, options) => {
    if (options?.method === 'PUT' && String(input).endsWith('/issues/7')) {
      headers.push(options.headers!)
      if (conflict) return Response.json({ detail: 'This record changed.' }, { status: 412 })
    }
    return original(input, options)
  })
  const user = userEvent.setup()
  render(<App />)
  await user.click(await screen.findByRole('button', { name: 'Open issue Fix checkout' }))
  await user.clear(screen.getByLabelText('Issue title'))
  await user.type(screen.getByLabelText('Issue title'), 'My unsaved draft')
  issues = [{ ...issue, title: 'Another saved edit', version: 2 }]
  await user.click(screen.getByRole('button', { name: 'Save changes' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('This record changed.')
  expect(screen.getByLabelText('Issue title')).toHaveValue('My unsaved draft')
  expect(new Headers(headers[0]).get('If-Match')).toBe('"1"')
  await user.click(screen.getByRole('button', { name: 'Reload latest record (discard draft)' }))
  await waitFor(() => expect(screen.getByLabelText('Issue title')).toHaveValue('Another saved edit'))
  conflict = false
  await user.click(screen.getByRole('button', { name: 'Save changes' }))
  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
  expect(new Headers(headers[1]).get('If-Match')).toBe('"2"')
})

test('retrying a failed create keeps its key while a new action gets a new key', async () => {
  issues = []
  const original = vi.mocked(fetch).getMockImplementation()!
  const keys: string[] = []
  vi.mocked(fetch).mockImplementation(async (input, options) => {
    if (options?.method === 'POST' && String(input).endsWith('/issues')) {
      keys.push(new Headers(options.headers).get('Idempotency-Key')!)
      if (keys.length === 1) throw new TypeError('Connection interrupted.')
    }
    return original(input, options)
  })
  const user = userEvent.setup()
  render(<App />)
  await user.click(await screen.findByRole('button', { name: '+ New issue' }))
  await user.type(screen.getByLabelText('Issue title'), 'Retry safely')
  await user.click(screen.getByRole('button', { name: 'Create issue' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('Connection interrupted.')
  await user.click(screen.getByRole('button', { name: 'Create issue' }))
  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
  expect(keys[0]).toBeTruthy(); expect(keys[0]).toBe(keys[1])
  await user.click(screen.getByRole('button', { name: '+ New issue' }))
  await user.type(screen.getByLabelText('Issue title'), 'Retry safely')
  await user.click(screen.getByRole('button', { name: 'Create issue' }))
  await waitFor(() => expect(keys).toHaveLength(3))
  expect(keys[2]).not.toBe(keys[1])
})


test('opens an inbox notification in its actual workspace and project', async () => {
  const original = vi.mocked(fetch).getMockImplementation()!
  vi.mocked(fetch).mockImplementation(async (input, options) => {
    if (String(input) === '/api/notifications') return Response.json({ items: [{ id: 3, workspace_id: 1, project_id: 1, issue_id: 7, issue_number: 7, kind: 'comment', actor_username: 'member', created_at: '2026-01-01', read_at: null }], next_before_id: null })
    return original(input, options)
  })
  const user = userEvent.setup()
  render(<App />)
  await user.click(await screen.findByRole('button', { name: 'Notifications' }))
  await user.click(await screen.findByRole('button', { name: 'Open issue ISS-7' }))
  expect(await screen.findByLabelText('Issue title')).toHaveValue('Fix checkout')
  expect(screen.getByRole('dialog')).toHaveAccessibleName('Edit issue ISS-7')
  await user.click(screen.getByRole('button', { name: 'Close dialog' }))
  expect(screen.getByRole('heading', { name: 'Website launch' })).toBeVisible()
  expect(screen.getByRole('button', { name: 'Open issue Fix checkout' })).toBeVisible()
})
