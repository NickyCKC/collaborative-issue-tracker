import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, expect, test, vi } from 'vitest'
import App from './App'

const project = { id: 1, workspace_id: 1, name: 'Website launch', description: 'Launch checklist', created_at: '2026-10-24T00:00:00Z' }
const issue = { id: 7, project_id: 1, title: 'Fix checkout', description: 'Steps', status: 'todo', priority: 'high', created_at: '2026-10-24T00:00:00Z', updated_at: '2026-10-24T00:00:00Z' }
let projects: typeof project[]
let issues: typeof issue[]
let failSave: boolean

beforeEach(() => {
  projects = [project]
  issues = [issue]
  failSave = false
  vi.stubGlobal('fetch', vi.fn(async (url: string, options?: RequestInit) => {
    const method = options?.method ?? 'GET'
    if (method === 'POST' && failSave) return new Response(JSON.stringify({ detail: 'Database temporarily unavailable.' }), { status: 503 })
    if (url === '/api/workspace') return Response.json({ id: 1, name: 'Development workspace' })
    if (url === '/api/projects' && method === 'POST') {
      const saved = { ...project, ...JSON.parse(String(options?.body)) }
      projects = [saved]
      return Response.json(saved, { status: 201 })
    }
    if (url === '/api/projects') return Response.json(projects)
    if (url === '/api/projects/1' && method === 'PUT') {
      projects = [{ ...project, ...JSON.parse(String(options?.body)) }]
      return Response.json(projects[0])
    }
    if (url === '/api/projects/1' && method === 'DELETE') {
      if (issues.length) return Response.json({ detail: "Delete the project's issues before deleting the project." }, { status: 409 })
      projects = []
      return new Response(null, { status: 204 })
    }
    if (method === 'PUT') {
      issues = [{ ...issue, ...JSON.parse(String(options?.body)) }]
      return Response.json(issues[0])
    }
    if (method === 'POST') {
      const saved = { ...issue, ...JSON.parse(String(options?.body)) }
      issues = [saved]
      return Response.json(saved, { status: 201 })
    }
    if (method === 'DELETE') { issues = []; return new Response(null, { status: 204 }) }
    return Response.json(issues)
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
