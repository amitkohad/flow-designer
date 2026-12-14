import { getAuthHeaders } from './auth'

const API_BASE = import.meta.env.VITE_API_BASE ?? 'http://127.0.0.1:8000'

export const DEFAULT_TENANT_ID = 'acme'
export const WORKSPACE_LABEL = 'Acme Ops'

export class ApiError extends Error {
  status: number
  body: string

  constructor(status: number, body: string) {
    super(body || `HTTP ${status}`)
    this.name = 'ApiError'
    this.status = status
    this.body = body
  }

  get isForbidden(): boolean {
    return this.status === 403
  }
}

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
    throw new ApiError(res.status, detail || `HTTP ${res.status}`)
  }
  return (await res.json()) as T
}

function withAuth(init: RequestInit = {}): RequestInit {
  const headers = new Headers(init.headers)
  const auth = getAuthHeaders()
  headers.set('X-Flowforge-User', auth['X-Flowforge-User'])
  headers.set('X-Flowforge-Roles', auth['X-Flowforge-Roles'])
  return { ...init, headers }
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
  const res = await fetch(`${API_BASE}/api/flows?${params}`, withAuth())
  return parseJson<FlowListItem[]>(res)
}

export async function createFlow(name = 'Untitled flow'): Promise<FlowDraft> {
  const res = await fetch(
    `${API_BASE}/api/flows`,
    withAuth({
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify({
        tenant_id: DEFAULT_TENANT_ID,
        name,
      }),
    }),
  )
  return parseJson<FlowDraft>(res)
}

export async function getFlow(flowId: string): Promise<FlowDraft> {
  const res = await fetch(`${API_BASE}/api/flows/${flowId}`, withAuth())
  return parseJson<FlowDraft>(res)
}

export async function saveDraft(
  flowId: string,
  draft_graph: FlowDraft['draft_graph'],
): Promise<FlowDraft> {
  const res = await fetch(
    `${API_BASE}/api/flows/${flowId}/draft`,
    withAuth({
      method: 'PUT',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify({ draft_graph }),
    }),
  )
  return parseJson<FlowDraft>(res)
}

export async function runNow(
  flowId: string,
  inputs: Record<string, unknown> = {},
): Promise<RunStartResult> {
  const res = await fetch(
    `${API_BASE}/api/flows/${flowId}/run-now`,
    withAuth({
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify({ inputs }),
    }),
  )
  return parseJson<RunStartResult>(res)
}

export async function getWebhookTrigger(
  flowId: string,
): Promise<WebhookTrigger | null> {
  const res = await fetch(
    `${API_BASE}/api/flows/${flowId}/triggers/webhook`,
    withAuth(),
  )
  if (res.status === 404) {
    return null
  }
  return parseJson<WebhookTrigger>(res)
}

export async function configureWebhook(
  flowId: string,
  options: { flow_version?: number; rotate_token?: boolean } = {},
): Promise<WebhookTrigger> {
  const res = await fetch(
    `${API_BASE}/api/flows/${flowId}/triggers/webhook`,
    withAuth({
      method: 'PUT',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify(options),
    }),
  )
  return parseJson<WebhookTrigger>(res)
}

export type ApprovalDecision = 'approve' | 'reject'

export type DecisionResult = {
  status: 'accepted'
  task_id: string
  decision: ApprovalDecision
  actor: string
  note: string | null
}

export async function submitApprovalDecision(options: {
  taskId?: string
  decision: ApprovalDecision
  note?: string
}): Promise<DecisionResult> {
  const res = await fetch(
    `${API_BASE}/api/approvals/decisions`,
    withAuth({
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify({
        task_id: options.taskId ?? 'demo-approve-vendor',
        decision: options.decision,
        note: options.note ?? null,
      }),
    }),
  )
  return parseJson<DecisionResult>(res)
}

export type ConnectorAuthStatus =
  | 'not_configured'
  | 'configured'
  | 'not_required'

export type ConnectorField = {
  key: string
  label: string
  secret: boolean
  input: 'text' | 'password' | 'url'
  required: boolean
  placeholder: string
}

export type ConnectorCatalogItem = {
  type: string
  title: string
  description: string
  activity_name: string
  auth_mode: 'credentials' | 'optional' | 'none'
  auth_status: ConnectorAuthStatus
  instance_id: string | null
  secret_ref: string | null
  has_secret: boolean
  config: Record<string, unknown>
  fields: ConnectorField[]
}

export async function listConnectors(
  tenantId = DEFAULT_TENANT_ID,
): Promise<ConnectorCatalogItem[]> {
  const params = new URLSearchParams({ tenant_id: tenantId })
  const res = await fetch(
    `${API_BASE}/api/connectors?${params}`,
    withAuth(),
  )
  return parseJson<ConnectorCatalogItem[]>(res)
}

export async function configureConnector(
  connectorType: string,
  options: {
    tenantId?: string
    credentials?: Record<string, string>
    config?: Record<string, unknown>
  } = {},
): Promise<ConnectorCatalogItem> {
  const res = await fetch(
    `${API_BASE}/api/connectors/${encodeURIComponent(connectorType)}/configure`,
    withAuth({
      method: 'PUT',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify({
        tenant_id: options.tenantId ?? DEFAULT_TENANT_ID,
        credentials: options.credentials ?? {},
        config: options.config ?? {},
      }),
    }),
  )
  return parseJson<ConnectorCatalogItem>(res)
}

export async function clearConnectorCredentials(
  connectorType: string,
  tenantId = DEFAULT_TENANT_ID,
): Promise<ConnectorCatalogItem> {
  const params = new URLSearchParams({ tenant_id: tenantId })
  const res = await fetch(
    `${API_BASE}/api/connectors/${encodeURIComponent(connectorType)}/credentials?${params}`,
    withAuth({ method: 'DELETE' }),
  )
  return parseJson<ConnectorCatalogItem>(res)
}

export type RunListItem = {
  workflow_id: string
  run_id: string
  workflow_type: string
  status: string | null
  start_time: string | null
  close_time: string | null
  task_queue: string
  tenant_id: string | null
  flow_id: string | null
  flow_version: string | null
  source: 'visibility'
}

export type RunsListResponse = {
  items: RunListItem[]
  query: {
    tenant_id: string
    flow_id: string | null
    flow_version: string | null
    status: string | null
    limit: number
  }
  consistency_note: string
}

export type RunDetail = {
  workflow_id: string
  run_id: string
  workflow_type: string
  status: string | null
  start_time: string | null
  close_time: string | null
  task_queue: string
  history_length: number
  tenant_id: string | null
  flow_id: string | null
  flow_version: string | null
  search_attributes: Record<string, string>
  source: 'describe'
  consistency_note: string
}

export async function listRuns(options: {
  tenantId?: string
  flowId?: string
  flowVersion?: string
  status?: string
  limit?: number
}): Promise<RunsListResponse> {
  const params = new URLSearchParams({
    tenant_id: options.tenantId ?? DEFAULT_TENANT_ID,
  })
  if (options.flowId?.trim()) {
    params.set('flow_id', options.flowId.trim())
  }
  if (options.flowVersion?.trim()) {
    params.set('flow_version', options.flowVersion.trim())
  }
  if (options.status?.trim()) {
    params.set('status', options.status.trim())
  }
  if (options.limit != null) {
    params.set('limit', String(options.limit))
  }
  const res = await fetch(`${API_BASE}/api/runs?${params}`, withAuth())
  return parseJson<RunsListResponse>(res)
}

export async function getRun(
  workflowId: string,
  runId?: string,
): Promise<RunDetail> {
  const params = new URLSearchParams()
  if (runId) {
    params.set('run_id', runId)
  }
  const qs = params.toString()
  const res = await fetch(
    `${API_BASE}/api/runs/${encodeURIComponent(workflowId)}${qs ? `?${qs}` : ''}`,
    withAuth(),
  )
  return parseJson<RunDetail>(res)
}
