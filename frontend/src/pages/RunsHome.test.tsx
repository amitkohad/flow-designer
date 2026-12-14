import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { AppShell } from '../components/AppShell'
import { RunsHome } from './RunsHome'

const sampleList = {
  items: [
    {
      workflow_id: 'wf-vendor-1',
      run_id: 'run-aaa',
      workflow_type: 'FlowforgeFlow',
      status: 'RUNNING',
      start_time: new Date().toISOString(),
      close_time: null,
      task_queue: 'flowforge',
      tenant_id: 'acme',
      flow_id: 'flow-vendor',
      flow_version: '3',
      source: 'visibility' as const,
    },
    {
      workflow_id: 'wf-other',
      run_id: 'run-bbb',
      workflow_type: 'FlowforgeFlow',
      status: 'COMPLETED',
      start_time: new Date().toISOString(),
      close_time: new Date().toISOString(),
      task_queue: 'flowforge',
      tenant_id: 'acme',
      flow_id: 'flow-other',
      flow_version: '1',
      source: 'visibility' as const,
    },
  ],
  query: {
    tenant_id: 'acme',
    flow_id: null,
    flow_version: null,
    status: null,
    limit: 50,
  },
  consistency_note:
    'Runs list is backed by Temporal Visibility and may lag briefly. Never secrets or PII.',
}

function renderRuns() {
  return render(
    <MemoryRouter initialEntries={['/runs']}>
      <Routes>
        <Route element={<AppShell />}>
          <Route path="/runs" element={<RunsHome />} />
          <Route path="/runs/:workflowId" element={<div>Run detail</div>} />
        </Route>
      </Routes>
    </MemoryRouter>,
  )
}

describe('Runs home (F1)', () => {
  afterEach(() => {
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
  })

  it('shows Visibility list with eventual-consistency copy', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => Response.json(sampleList)) as unknown as typeof fetch,
    )

    renderRuns()

    expect(screen.getByRole('heading', { name: 'Runs' })).toBeInTheDocument()
    await waitFor(() => {
      expect(screen.getByText('wf-vendor-1')).toBeInTheDocument()
    })
    expect(screen.getByRole('note')).toHaveTextContent(/Visibility/i)
    expect(screen.getByRole('note')).toHaveTextContent(/secrets or PII/i)
    expect(screen.getByText('flow-vendor')).toBeInTheDocument()
  })

  it('filters by FlowId via Visibility query params', async () => {
    const user = userEvent.setup()
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input)
      if (url.includes('flow_id=flow-vendor')) {
        return Response.json({
          ...sampleList,
          items: [sampleList.items[0]],
          query: { ...sampleList.query, flow_id: 'flow-vendor' },
        })
      }
      return Response.json(sampleList)
    }) as unknown as typeof fetch
    vi.stubGlobal('fetch', fetchMock)

    renderRuns()
    await waitFor(() => {
      expect(screen.getByText('wf-vendor-1')).toBeInTheDocument()
    })

    const input = screen.getByLabelText('Filter by FlowId')
    await user.clear(input)
    await user.type(input, 'flow-vendor')

    await waitFor(() => {
      const called = (fetchMock as unknown as ReturnType<typeof vi.fn>).mock.calls.some(
        (call) => String(call[0]).includes('flow_id=flow-vendor'),
      )
      expect(called).toBe(true)
    })
  })
})
