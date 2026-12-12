const API_BASE = import.meta.env.VITE_API_BASE ?? 'http://127.0.0.1:8000'

export const DEFAULT_TENANT_ID = 'acme'
export const WORKSPACE_LABEL = 'Acme Ops'

export type FlowStatus = 'draft' | 'published'

export type FlowListItem = {
  id: string
  tenant_id: string
  name: string
  description: string | null
  status: FlowStatus
  latest_version: number | null
  updated_at: string
}

export type FlowDraft = {
  id: string
  tenant_id: string
  name: string
  description: string | null
  draft_graph: {
    nodes: unknown[]
    edges: unknown[]
    meta?: Record<string, unknown>
  }
  latest_version: number | null
}

export type RunStartResult = {
  status: string
  workflow_id: string
  run_id: string | null
  flow_id: string
  flow_version: number
  trigger: string
}

export type WebhookTrigger = {
  flow_id: string
  flow_version: number
  token: string
  path: string
  enabled: boolean
  created_at: string
}

async function parseJson<T>(res: Response): Promise<T> {
  if (!res.ok) {
    const detail = await res.text()
    throw new Error(detail || `HTTP ${res.status}`)
  }
  return (await res.json()) as T
}

export async function listFlows(options: {
  tenantId?: string
  q?: string
  status?: 'all' | FlowStatus
}): Promise<FlowListItem[]> {
  const params = new URLSearchParams({
    tenant_id: options.tenantId ?? DEFAULT_TENANT_ID,
  })
  if (options.q?.trim()) {
    params.set('q', options.q.trim())
  }
  if (options.status && options.status !== 'all') {
    params.set('status', options.status)
  }
  const res = await fetch(`${API_BASE}/api/flows?${params}`)
  return parseJson<FlowListItem[]>(res)
}

export async function createFlow(name = 'Untitled flow'): Promise<FlowDraft> {
  const res = await fetch(`${API_BASE}/api/flows`, {
    method: 'POST',
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify({
      tenant_id: DEFAULT_TENANT_ID,
      name,
    }),
  })
  return parseJson<FlowDraft>(res)
}

export async function getFlow(flowId: string): Promise<FlowDraft> {
  const res = await fetch(`${API_BASE}/api/flows/${flowId}`)
  return parseJson<FlowDraft>(res)
}

export async function saveDraft(
  flowId: string,
  draft_graph: FlowDraft['draft_graph'],
): Promise<FlowDraft> {
  const res = await fetch(`${API_BASE}/api/flows/${flowId}/draft`, {
    method: 'PUT',
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify({ draft_graph }),
  })
  return parseJson<FlowDraft>(res)
}

export async function runNow(
  flowId: string,
  inputs: Record<string, unknown> = {},
): Promise<RunStartResult> {
  const res = await fetch(`${API_BASE}/api/flows/${flowId}/run-now`, {
    method: 'POST',
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify({ inputs }),
  })
  return parseJson<RunStartResult>(res)
}

export async function getWebhookTrigger(
  flowId: string,
): Promise<WebhookTrigger | null> {
  const res = await fetch(`${API_BASE}/api/flows/${flowId}/triggers/webhook`)
  if (res.status === 404) {
    return null
  }
  return parseJson<WebhookTrigger>(res)
}

export async function configureWebhook(
  flowId: string,
  options: { flow_version?: number; rotate_token?: boolean } = {},
): Promise<WebhookTrigger> {
  const res = await fetch(`${API_BASE}/api/flows/${flowId}/triggers/webhook`, {
    method: 'PUT',
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify(options),
  })
  return parseJson<WebhookTrigger>(res)
}
