import { render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { AppShell } from '../components/AppShell'
import { RunDetailPage } from './RunDetail'

const sampleDetail = {
  workflow_id: 'wf-vendor-1',
  run_id: 'run-aaa',
  workflow_type: 'FlowforgeFlow',
  status: 'COMPLETED',
  start_time: new Date().toISOString(),
  close_time: new Date().toISOString(),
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
}

describe('Run detail Describe (F1)', () => {
  afterEach(() => {
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
  })

  it('loads authoritative Describe state for a workflow id', async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input)
      expect(url).toContain('/api/runs/wf-vendor-1')
      expect(url).toContain('run_id=run-aaa')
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
      expect(screen.getByText('COMPLETED')).toBeInTheDocument()
    })
    expect(screen.getByText(/Authoritative state from Describe/i)).toBeInTheDocument()
    expect(screen.getByText('FlowId')).toBeInTheDocument()
    expect(screen.getByText('flow-vendor')).toBeInTheDocument()
    expect(screen.getByText(/zero secrets or PII/i)).toBeInTheDocument()
  })
})
