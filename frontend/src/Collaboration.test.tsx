import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test, vi } from 'vitest'
import Team from './Team'
import Discussion from './Discussion'
import type { Comment, Invitation, Request } from './api'

test('owner creates a code once, revokes it, and confirms removal', async () => {
  let invitations: Invitation[] = []
  const calls = vi.fn(async (path: string, options?: RequestInit) => {
    if (options?.method === 'POST') { invitations = [{ id: 3, username: 'colleague', expires_at: '2099-01-01' }]; return { ...invitations[0], token: 'a'.repeat(43) } }
    if (options?.method === 'DELETE') { invitations = []; return undefined }
    return invitations
  })
  const changed = vi.fn()
  const user = userEvent.setup()
  render(<Team workspace={{ id: 1, version: 1, name: 'Team', role: 'owner' }} members={[{ user_id: 2, username: 'colleague', role: 'member' }]} request={calls as Request} onClose={() => {}} onChanged={changed} />)
  await user.type(screen.getByLabelText('Invite username'), 'colleague')
  await user.click(screen.getByRole('button', { name: 'Create invitation' }))
  expect(await screen.findByLabelText('Invitation code')).toHaveValue('a'.repeat(43))
  await user.click(await screen.findByRole('button', { name: 'Revoke colleague' }))
  await waitFor(() => expect(screen.queryByLabelText('Invitation code')).not.toBeInTheDocument())
  await user.click(screen.getByRole('button', { name: 'Remove colleague' }))
  expect(changed).not.toHaveBeenCalled()
  await user.click(screen.getByRole('button', { name: 'Confirm removal' }))
  await waitFor(() => expect(changed).toHaveBeenCalledOnce())
  expect(calls).toHaveBeenCalledWith('/workspaces/1/members/2', { method: 'DELETE' })
})

test('last-owner errors remain visible and do not claim a membership change', async () => {
  const request = vi.fn(async (_path: string, options?: RequestInit) => {
    if (options?.method === 'PUT') throw new Error('A workspace must retain at least one Owner.')
    return []
  }) as Request
  const changed = vi.fn()
  const user = userEvent.setup()
  render(<Team workspace={{ id: 1, version: 1, name: 'Team', role: 'owner' }} members={[{ user_id: 1, username: 'owner', role: 'owner' }]} request={request} onClose={() => {}} onChanged={changed} />)
  await user.click(screen.getByRole('button', { name: 'Make member owner' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('retain at least one Owner')
  expect(changed).not.toHaveBeenCalled()
})

test('member directory offers no membership controls', () => {
  render(<Team workspace={{ id: 1, version: 1, name: 'Team', role: 'member' }} members={[{ user_id: 1, username: 'owner', role: 'owner' }]} request={vi.fn() as Request} onClose={() => {}} onChanged={() => {}} />)
  expect(screen.queryByLabelText('Invite username')).not.toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Make member owner' })).not.toBeInTheDocument()
})

test('comments support author edits, confirmed deletion, history and literal text', async () => {
  let comments: Comment[] = [{ id: 1, version: 1, author_id: 2, username: 'other', body: 'Other note', created_at: '2026-01-01', updated_at: '2026-01-01' }]
  const request = vi.fn(async (path: string, options?: RequestInit) => {
    if (path.endsWith('/activity')) return { items: [{ id: 1, issue_number: 7, username: 'owner', action: 'issue_created', details: { title: 'Work' }, created_at: '2026-01-01' }], next_before_id: null }
    if (options?.method === 'POST') comments.push({ id: 2, version: 1, author_id: 1, username: 'owner', body: JSON.parse(String(options.body)).body, created_at: '2026-01-01', updated_at: '2026-01-01' })
    if (options?.method === 'PUT') comments[1].body = JSON.parse(String(options.body)).body
    if (options?.method === 'DELETE') comments = comments.filter(comment => comment.id !== 2)
    return { items: comments.map(comment => ({ ...comment })), next_before_id: null }
  }) as Request
  const user = userEvent.setup()
  render(<Discussion projectId={1} issueId={7} userId={1} request={request} />)
  expect(await screen.findByText('Other note')).toBeVisible()
  expect(screen.queryByRole('button', { name: 'Edit comment 1' })).not.toBeInTheDocument()
  await user.type(screen.getByLabelText('New comment'), '<b>My note</b>')
  await user.click(screen.getByRole('button', { name: 'Add comment' }))
  expect(await screen.findByText('<b>My note</b>')).toBeVisible()
  await user.click(screen.getByRole('button', { name: 'Edit comment 2' }))
  await user.clear(screen.getByLabelText('Edit comment'))
  await user.type(screen.getByLabelText('Edit comment'), 'Revised')
  await user.click(screen.getByRole('button', { name: 'Save comment' }))
  expect(await screen.findByText('Revised')).toBeVisible()
  await user.click(screen.getByRole('button', { name: 'Delete comment 2' }))
  expect(screen.getByText('Revised')).toBeVisible()
  await user.click(screen.getByRole('button', { name: 'Confirm delete comment' }))
  await waitFor(() => expect(screen.queryByText('Revised')).not.toBeInTheDocument())
  expect(screen.getByRole('heading', { name: 'Activity history' })).toBeVisible()
})

test('failed comment submission retains entered text for retry', async () => {
  const request = vi.fn(async (_path: string, options?: RequestInit) => {
    if (options?.method === 'POST') throw new Error('Connection interrupted.')
    return { items: [], next_before_id: null }
  }) as Request
  const user = userEvent.setup()
  render(<Discussion projectId={1} issueId={7} userId={1} request={request} />)
  await user.type(screen.getByLabelText('New comment'), 'Keep this note')
  await user.click(screen.getByRole('button', { name: 'Add comment' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('Connection interrupted.')
  expect(screen.getByLabelText('New comment')).toHaveValue('Keep this note')
})
