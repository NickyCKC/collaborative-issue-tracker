export type Project = { id: number; workspace_id: number; name: string; description: string; created_at: string }
export type Issue = {
  id: number; project_id: number; title: string; description: string
  status: 'todo' | 'in_progress' | 'done'; priority: 'low' | 'medium' | 'high'
  created_at: string; updated_at: string
}

export async function api<T>(path: string, options: RequestInit = {}): Promise<T> {
  const response = await fetch(`/api${path}`, {
    ...options,
    headers: { ...(options.body ? { 'Content-Type': 'application/json' } : {}), ...options.headers },
  })
  if (!response.ok) {
    const body = await response.json().catch(() => null)
    const detail = body?.detail
    const message = typeof detail === 'string' ? detail
      : Array.isArray(detail) ? detail.map((item: { loc: string[]; msg: string }) => `${item.loc.slice(1).join('.')}: ${item.msg}`).join('; ')
      : `Request failed (${response.status}). Please try again.`
    throw new Error(message)
  }
  return response.status === 204 ? undefined as T : response.json()
}
