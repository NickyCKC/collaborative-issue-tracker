export type Project = { id: number; version: number; workspace_id: number; name: string; description: string; created_at: string }
export type Auth = { user: { id: number; username: string }; csrf_token: string; expires_at: string; recovery_code?: string }
export type Workspace = { id: number; version: number; name: string; role: 'owner' | 'member' }
export type Member = { user_id: number; username: string; role: 'owner' | 'member' }
export type Issue = {
  id: number; version: number; project_id: number; title: string; description: string
  status: 'todo' | 'in_progress' | 'done'; priority: 'low' | 'medium' | 'high'
  assignee_id: number | null; created_at: string; updated_at: string
}

let csrfToken: string | null = null
export function setCsrfToken(token: string | null) { csrfToken = token }

export class ApiError extends Error {
  constructor(message: string, public status: number) { super(message) }
}

export async function api<T>(path: string, options: RequestInit = {}): Promise<T> {
  const changesData = !['GET', 'HEAD', 'OPTIONS'].includes(options.method ?? 'GET')
  const response = await fetch(`/api${path}`, {
    credentials: 'same-origin',
    ...options,
    headers: { ...(options.body ? { 'Content-Type': 'application/json' } : {}),
      ...(changesData && csrfToken ? { 'X-CSRF-Token': csrfToken } : {}), ...options.headers },
  })
  if (!response.ok) {
    const body = await response.json().catch(() => null)
    const detail = body?.detail
    const message = typeof detail === 'string' ? detail
      : Array.isArray(detail) ? detail.map((item: { loc: string[]; msg: string }) => `${item.loc.slice(1).join('.')}: ${item.msg}`).join('; ')
      : `Request failed (${response.status}). Please try again.`
    throw new ApiError(message, response.status)
  }
  return response.status === 204 ? undefined as T : response.json()
}

export type Invitation = { id: number; username: string; expires_at: string; token?: string }
export type Comment = { id: number; version: number; author_id: number | null; username: string | null; body: string; created_at: string; updated_at: string }
export type Activity = { id: number; issue_number: number; username: string | null; action: string; details: Record<string, unknown>; created_at: string }
export type Request = <T>(path: string, options?: RequestInit) => Promise<T>

export type Page<T> = { items: T[]; next_before_id: number | null }
export type IssuePage = Page<Issue> & { total: number; in_progress: number; done: number; through_id: number }

export type CreationAttempt = { body: string; key: string } | null
export function creationHeaders(attempt: { current: CreationAttempt }, body: string) {
  if (!attempt.current || attempt.current.body !== body) attempt.current = { body, key: crypto.randomUUID() }
  return { 'Idempotency-Key': attempt.current.key }
}
export function versionHeaders(version: number) { return { 'If-Match': `"${version}"` } }

export type InboxItem = { id: number; workspace_id: number; project_id: number | null; issue_id: number | null; issue_number: number; kind: 'assignment' | 'comment'; actor_username: string | null; created_at: string; read_at: string | null }
export type DeliveryJob = { id: number; recipient: string; issue_number: number; kind: string; state: string; attempts: number; available_at: string; last_error: string | null }
export type DeliveryPage = Page<DeliveryJob> & { counts: Record<string, number> }
