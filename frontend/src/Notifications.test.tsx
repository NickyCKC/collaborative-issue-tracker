import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test, vi } from 'vitest'
import Notifications, { Delivery } from './Notifications'
import type { InboxItem, Request } from './api'

const item: InboxItem = { id: 4, workspace_id: 1, project_id: 2, issue_id: 7, issue_number: 7, kind: 'assignment', actor_username: 'owner', created_at: '2026-01-01', read_at: null }

test('inbox refreshes after failure, opens issues, marks read and loads older entries', async () => {
  let read = false
  let first = true
  const request = vi.fn(async (path: string, options?: RequestInit) => {
    if (first) { first = false; throw new Error('Temporarily unavailable.') }
    if (options?.method === 'PUT') { read = true; return undefined }
    if (path.includes('before_id')) return { items: [{ ...item, id: 3, issue_id: null, issue_number: 6, read_at: '2026-01-01' }], next_before_id: null }
    return { items: [{ ...item, read_at: read ? '2026-01-01' : null }], next_before_id: 4 }
  }) as Request
  const open = vi.fn(async () => {})
  const user = userEvent.setup()
  render(<Notifications request={request} onClose={() => {}} onOpen={open} />)
  expect(await screen.findByRole('alert')).toHaveTextContent('Temporarily unavailable.')
  await user.click(screen.getByRole('button', { name: 'Refresh notifications' }))
  expect(await screen.findByText('Unread')).toBeVisible()
  await user.click(screen.getByRole('button', { name: 'Open issue ISS-7' }))
  expect(open).toHaveBeenCalledWith(item)
  await user.click(screen.getByRole('button', { name: 'Mark notification 4 read' }))
  expect(await screen.findByText('Read')).toBeVisible()
  expect(screen.queryByRole('button', { name: 'Mark notification 4 read' })).not.toBeInTheDocument()
  await user.click(screen.getByRole('button', { name: 'Load older notifications' }))
  await waitFor(() => expect(screen.queryByRole('button', { name: 'Load older notifications' })).not.toBeInTheDocument())
  expect(screen.getAllByRole('listitem')).toHaveLength(2)
  expect(screen.queryByRole('button', { name: 'Open issue ISS-6' })).not.toBeInTheDocument()
})

test('owner sees bounded attempts, filters failures and retries a failed job', async () => {
  let failed = true
  let retryFails = true
  const request = vi.fn(async (_path: string, options?: RequestInit) => {
    if (options?.method === 'POST') {
      if (retryFails) throw new Error('Unable to retry right now.')
      failed = false
      return { status: 'pending' }
    }
    return { items: [{ id: 8, recipient: 'member', issue_number: 7, kind: 'assignment', state: failed ? 'failed' : 'pending', attempts: failed ? 5 : 0, last_error: failed ? 'Delivery failed (RuntimeError).' : null, available_at: '2026-01-01' }], counts: { failed: failed ? 1 : 0, pending: failed ? 0 : 1 }, next_before_id: null }
  }) as Request
  const user = userEvent.setup()
  render(<Delivery workspaceId={1} request={request} onClose={() => {}} />)
  expect(await screen.findByText('Attempts: 5 / 5')).toBeVisible()
  await user.selectOptions(screen.getByLabelText('Delivery state'), 'failed')
  await waitFor(() => expect(request).toHaveBeenCalledWith('/workspaces/1/notification-jobs?state=failed'))
  await user.click(await screen.findByRole('button', { name: 'Retry job 8' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('Unable to retry right now.')
  expect(screen.getByText('Attempts: 5 / 5')).toBeVisible()
  retryFails = false
  await user.click(screen.getByRole('button', { name: 'Retry job 8' }))
  expect(await screen.findByText('Attempts: 0 / 5')).toBeVisible()
  expect(screen.queryByRole('button', { name: 'Retry job 8' })).not.toBeInTheDocument()
})

test('empty inbox has an explicit empty state', async () => {
  render(<Notifications request={vi.fn(async () => ({ items: [], next_before_id: null })) as Request} onClose={() => {}} onOpen={async () => {}} />)
  expect(await screen.findByText('No notifications yet.')).toBeVisible()
})
