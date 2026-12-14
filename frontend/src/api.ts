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

function formatErrorBody(detail: string): string {
  let message = detail
  try {
    const parsed = JSON.parse(detail) as { detail?: unknown }
    if (typeof parsed.detail === 'string') {
      message = parsed.detail
    } else if (
      parsed.detail &&
      typeof parsed.detail === 'object' &&
      'message' in (parsed.detail as object)
    ) {
      message = String((parsed.detail as { message: unknown }).message)
    } else if (parsed.detail != null) {
      message = JSON.stringify(parsed.detail)
    }
  } catch {
    // keep raw text
  }
  return message
}

async function parseJson<T>(res: Response): Promise<T> {
  if (!res.ok) {
    const detail = await res.text()
    throw new ApiError(res.status, formatErrorBody(detail || `HTTP ${res.status}`))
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

function tenantParam(tenantId = DEFAULT_TENANT_ID): string {
  return `tenant_id=${encodeURIComponent(tenantId)}`
}

export type FlowVersionHistoryItem = {
  version: number
  changelog: string | null
  published_by: string | null
  published_at: string
  content_hash: string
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
  const res = await fetch(
    `${API_BASE}/api/flows/${flowId}?${tenantParam()}`,
    withAuth(),
  )
  return parseJson<FlowDraft>(res)
}

export async function saveDraft(
  flowId: string,
  draft_graph: FlowDraft['draft_graph'],
): Promise<FlowDraft> {
  const res = await fetch(
    `${API_BASE}/api/flows/${flowId}/draft?${tenantParam()}`,
    withAuth({
      method: 'PUT',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify({ draft_graph }),
    }),
  )
  return parseJson<FlowDraft>(res)
}

export async function publishFlow(
  flowId: string,
  changelog?: string,
): Promise<FlowVersionHistoryItem> {
  const res = await fetch(
    `${API_BASE}/api/flows/${flowId}/publish?${tenantParam()}`,
    withAuth({
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify({ changelog: changelog ?? null }),
    }),
  )
  const body = await parseJson<{
    version: number
    changelog: string | null
    published_by: string | null
    published_at: string
    content_hash: string
  }>(res)
  return {
    version: body.version,
    changelog: body.changelog,
    published_by: body.published_by,
    published_at: body.published_at,
    content_hash: body.content_hash,
  }
}

export async function listFlowVersions(
  flowId: string,
): Promise<FlowVersionHistoryItem[]> {
  const res = await fetch(
    `${API_BASE}/api/flows/${flowId}/versions?${tenantParam()}`,
    withAuth(),
  )
  return parseJson<FlowVersionHistoryItem[]>(res)
}

export async function runNow(
  flowId: string,
  inputs: Record<string, unknown> = {},
): Promise<RunStartResult> {
  const res = await fetch(
    `${API_BASE}/api/flows/${flowId}/run-now?${tenantParam()}`,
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
    `${API_BASE}/api/flows/${flowId}/triggers/webhook?${tenantParam()}`,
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
    `${API_BASE}/api/flows/${flowId}/triggers/webhook?${tenantParam()}`,
    withAuth({
      method: 'PUT',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify(options),
    }),
  )
  return parseJson<WebhookTrigger>(res)
}

export type ApprovalDecision = 'approve' | 'reject'

export type ApprovalDecisionAudit = {
  id: string
  actor_id: string
  decision: string
  note: string | null
  update_id: string | null
  decided_at: string
}

export type HumanTask = {
  id: string
  tenant_id: string
  workflow_id: string
  run_id: string | null
  flow_id: string
  flow_version: string
  node_id: string
  label: string | null
  status: string
  assignees: string[]
  created_at: string
  completed_at: string | null
  decision: ApprovalDecisionAudit | null
}

export type DecisionResult = {
  status: 'accepted'
  task_id: string
  decision: ApprovalDecision
  actor: string
  note: string | null
  workflow_id?: string | null
  update?: Record<string, unknown> | null
}

export async function listApprovals(options: {
  tenantId?: string
  status?: 'open' | 'completed' | 'all'
  assignee?: string
} = {}): Promise<HumanTask[]> {
  const params = new URLSearchParams({
    tenant_id: options.tenantId ?? DEFAULT_TENANT_ID,
  })
  if (options.status && options.status !== 'all') {
    params.set('status', options.status)
  }
  if (options.assignee?.trim()) {
    params.set('assignee', options.assignee.trim())
  }
  const res = await fetch(`${API_BASE}/api/approvals?${params}`, withAuth())
  return parseJson<HumanTask[]>(res)
}

export async function getApproval(taskId: string): Promise<HumanTask> {
  const res = await fetch(
    `${API_BASE}/api/approvals/${encodeURIComponent(taskId)}`,
    withAuth(),
  )
  return parseJson<HumanTask>(res)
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
        tenant_id: DEFAULT_TENANT_ID,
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

export type TimelineStep = {
  id: string
  kind: string
  title: string
  status: string
  started_at: string | null
  completed_at: string | null
  parallel_group: string | null
  activity_name: string | null
  activity_id: string | null
  error: string | null
  detail: Record<string, unknown>
  event_ids: number[]
}

export type HistoryEventSlice = {
  event_id: number
  event_type: string
  event_time: string | null
  summary: Record<string, unknown>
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
  timeline: TimelineStep[]
  timeline_source: string | null
  parallel_groups: string[]
  history_events: HistoryEventSlice[]
  can_cancel: boolean
  can_terminate: boolean
}

export type RunActionResult = {
  status: string
  workflow_id: string
  run_id: string | null
  actor: string
  reason: string | null
  action: 'cancel' | 'terminate'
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

export type ScheduleOverlap = 'skip'

export type ScheduleRecord = {
  schedule_id: string
  name: string
  tenant_id: string
  flow_id: string
  flow_version: number
  timezone: string
  hour: number
  minute: number
  overlap: ScheduleOverlap
  overlap_policy: string
  paused: boolean
  next_action_times: string[]
}

export type SchedulePreview = {
  timezone: string
  hour: number
  minute: number
  overlap: ScheduleOverlap
  overlap_policy: string
  next_action_times: string[]
}

export type CreateScheduleInput = {
  name: string
  flow_id: string
  flow_version: number
  timezone?: string
  hour?: number
  minute?: number
  overlap?: ScheduleOverlap
  tenant_id?: string
}

export async function listSchedules(
  tenantId = DEFAULT_TENANT_ID,
): Promise<ScheduleRecord[]> {
  const params = new URLSearchParams({ tenant_id: tenantId })
  const res = await fetch(`${API_BASE}/api/schedules?${params}`, withAuth())
  return parseJson<ScheduleRecord[]>(res)
}

export async function previewSchedule(input: {
  timezone: string
  hour: number
  minute: number
  overlap?: ScheduleOverlap
  count?: number
}): Promise<SchedulePreview> {
  const res = await fetch(
    `${API_BASE}/api/schedules/preview`,
    withAuth({
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify({
        timezone: input.timezone,
        hour: input.hour,
        minute: input.minute,
        overlap: input.overlap ?? 'skip',
        count: input.count ?? 5,
      }),
    }),
  )
  return parseJson<SchedulePreview>(res)
}

export async function createSchedule(
  input: CreateScheduleInput,
): Promise<ScheduleRecord> {
  const res = await fetch(
    `${API_BASE}/api/schedules`,
    withAuth({
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify({
        name: input.name,
        tenant_id: input.tenant_id ?? DEFAULT_TENANT_ID,
        flow_id: input.flow_id,
        flow_version: input.flow_version,
        timezone: input.timezone ?? 'Asia/Kolkata',
        hour: input.hour ?? 2,
        minute: input.minute ?? 0,
        overlap: input.overlap ?? 'skip',
      }),
    }),
  )
  return parseJson<ScheduleRecord>(res)
}

export async function cancelRun(
  workflowId: string,
  options: { runId?: string; reason?: string } = {},
): Promise<RunActionResult> {
  const res = await fetch(
    `${API_BASE}/api/runs/${encodeURIComponent(workflowId)}/cancel`,
    withAuth({
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify({
        run_id: options.runId ?? null,
        reason: options.reason ?? null,
      }),
    }),
  )
  return parseJson<RunActionResult>(res)
}

export async function terminateRun(
  workflowId: string,
  options: { runId?: string; reason?: string } = {},
): Promise<RunActionResult> {
  const res = await fetch(
    `${API_BASE}/api/runs/${encodeURIComponent(workflowId)}/terminate`,
    withAuth({
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify({
        run_id: options.runId ?? null,
        reason: options.reason ?? null,
      }),
    }),
  )
  return parseJson<RunActionResult>(res)
}
