import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { AppShell } from '../components/AppShell'
import { RunDetailPage } from './RunDetail'

const sampleDetail = {
  workflow_id: 'wf-vendor-1',
  run_id: 'run-aaa',
  workflow_type: 'FlowforgeFlow',
  status: 'RUNNING',
  start_time: new Date().toISOString(),
  close_time: null,
  task_queue: 'flowforge',
  history_length: 18,
  tenant_id: 'acme',
  flow_id: 'flow-vendor',
  flow_version: '3',
  search_attributes: {
    TenantId: 'acme',
    FlowId: 'flow-vendor',
    FlowVersion: '3',
  },
  source: 'describe' as const,
  consistency_note:
    'Authoritative state from DescribeWorkflowExecution. The Runs list is eventually consistent via Visibility.',
  timeline: [
    { id: 'n1', kind: 'Manual', title: 'Manual n1', status: 'started', started_at: null, completed_at: null, parallel_group: null, activity_name: null, activity_id: null, error: null, detail: {}, event_ids: [] },
    { id: 'split1', kind: 'Split', title: 'Split split1', status: 'started', started_at: null, completed_at: null, parallel_group: null, activity_name: null, activity_id: null, error: null, detail: {}, event_ids: [] },
    { id: 'b1', kind: 'Activity', title: 'HTTP b1', status: 'completed', started_at: null, completed_at: null, parallel_group: 'parallel-1', activity_name: 'http_request', activity_id: null, error: null, detail: {}, event_ids: [5] },
    { id: 'b2', kind: 'Activity', title: 'HTTP b2', status: 'failed', started_at: null, completed_at: null, parallel_group: 'parallel-1', activity_name: 'http_request', activity_id: null, error: 'connection refused', detail: { http: { ok: false, status_code: 500 } }, event_ids: [8] },
    { id: 'merge1', kind: 'Merge', title: 'Merge merge1', status: 'failed', started_at: null, completed_at: null, parallel_group: null, activity_name: null, activity_id: null, error: 'fail fast', detail: { policy_mode: 'wait_all' }, event_ids: [] },
  ],
  timeline_source: 'ir_steps+history',
  parallel_groups: ['parallel-1'],
  history_events: [
    { event_id: 1, event_type: 'EVENT_TYPE_WORKFLOW_EXECUTION_STARTED', event_time: new Date().toISOString(), summary: {} },
    { event_id: 8, event_type: 'EVENT_TYPE_ACTIVITY_TASK_FAILED', event_time: new Date().toISOString(), summary: { message: 'connection refused' } },
  ],
  can_cancel: true,
  can_terminate: true,
}

describe('Run detail timeline + ops (F2)', () => {
  afterEach(() => {
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
  })

  it('shows parallel Activities then Merge and failed error context', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => Response.json(sampleDetail)) as unknown as typeof fetch,
    )

    render(
      <MemoryRouter initialEntries={['/runs/wf-vendor-1?run_id=run-aaa']}>
        <Routes>
          <Route element={<AppShell />}>
            <Route path="/runs/:workflowId" element={<RunDetailPage />} />
          </Route>
        </Routes>
      </MemoryRouter>,
    )

    await waitFor(() => {
      expect(screen.getByText('Step timeline')).toBeInTheDocument()
    })
    expect(screen.getByRole('button', { name: /HTTP b1/i })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /HTTP b2/i })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Merge merge1/i })).toBeInTheDocument()
    expect(screen.getAllByText('parallel-1').length).toBeGreaterThan(0)
    expect(screen.getByTestId('step-error')).toHaveTextContent('connection refused')
    expect(screen.getByText(/zero secrets or PII/i)).toBeInTheDocument()
  })

  it('confirms Cancel then calls operate endpoint', async () => {
    const user = userEvent.setup()
    const confirmSpy = vi.spyOn(window, 'confirm').mockReturnValue(true)
    let canceled = false
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input)
      if (url.includes('/cancel') && init?.method === 'POST') {
        canceled = true
        return Response.json({
          status: 'cancel_accepted',
          workflow_id: 'wf-vendor-1',
          run_id: 'run-aaa',
          actor: 'priya-shah',
          reason: 'Canceled from Flowforge Runs UI',
          action: 'cancel',
        })
      }
      if (canceled) {
        return Response.json({
          ...sampleDetail,
          status: 'CANCELED',
          can_cancel: false,
          can_terminate: false,
        })
      }
      return Response.json(sampleDetail)
    }) as unknown as typeof fetch
    vi.stubGlobal('fetch', fetchMock)

    render(
      <MemoryRouter initialEntries={['/runs/wf-vendor-1?run_id=run-aaa']}>
        <Routes>
          <Route element={<AppShell />}>
            <Route path="/runs/:workflowId" element={<RunDetailPage />} />
          </Route>
        </Routes>
      </MemoryRouter>,
    )

    await waitFor(() => {
      expect(screen.getByRole('button', { name: 'Cancel' })).toBeInTheDocument()
    })
    await user.click(screen.getByRole('button', { name: 'Cancel' }))
    expect(confirmSpy).toHaveBeenCalled()
    await waitFor(() => {
      expect(screen.getByText(/Cancel accepted/i)).toBeInTheDocument()
    })
    const cancelCall = (fetchMock as unknown as ReturnType<typeof vi.fn>).mock.calls.find(
      (c) => String(c[0]).includes('/cancel'),
    )
    expect(cancelCall).toBeTruthy()
  })
})
