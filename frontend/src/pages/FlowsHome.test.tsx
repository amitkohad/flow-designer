import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { FlowsHome } from './FlowsHome'
import { AppShell } from '../components/AppShell'

const sampleRows = [
  {
    id: '11111111-1111-1111-1111-111111111111',
    tenant_id: 'acme',
    name: 'Vendor onboarding',
    description: null,
    status: 'published' as const,
    latest_version: 3,
    updated_at: new Date().toISOString(),
  },
  {
    id: '22222222-2222-2222-2222-222222222222',
    tenant_id: 'acme',
    name: 'Invoice approve',
    description: null,
    status: 'draft' as const,
    latest_version: null,
    updated_at: new Date().toISOString(),
  },
]

function renderHome() {
  return render(
    <MemoryRouter initialEntries={['/flows']}>
      <Routes>
        <Route element={<AppShell />}>
          <Route path="/flows" element={<FlowsHome />} />
          <Route
            path="/flows/:flowId"
            element={<div>Designer for flow</div>}
          />
        </Route>
      </Routes>
    </MemoryRouter>,
  )
}

describe('Flows home (B1)', () => {
  afterEach(() => {
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
  })

  it('shows sidebar nav and copper New flow for Acme Ops', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () =>
        Response.json(sampleRows),
      ) as unknown as typeof fetch,
    )

    renderHome()

    expect(screen.getByText('Flowforge')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Flows' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Runs' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Approvals' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Schedules' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Connectors' })).toBeInTheDocument()
    expect(screen.getByText('Acme Ops')).toBeInTheDocument()

    const cta = screen.getByRole('button', { name: '+ New flow' })
    expect(cta).toBeInTheDocument()
    expect(cta.className).toContain('btn-copper')

    await waitFor(() => {
      expect(screen.getByText('Vendor onboarding')).toBeInTheDocument()
    })
  })

  it('filters rows by search and opens Designer for a match', async () => {
    const user = userEvent.setup()
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input)
      if (url.includes('q=Vendor') || url.includes('q=vendor')) {
        return Response.json([sampleRows[0]])
      }
      return Response.json(sampleRows)
    })
    vi.stubGlobal('fetch', fetchMock as unknown as typeof fetch)

    renderHome()
    await waitFor(() => {
      expect(screen.getByText('Invoice approve')).toBeInTheDocument()
    })

    await user.type(screen.getByPlaceholderText('Search flows…'), 'Vendor')
    await waitFor(() => {
      expect(screen.getByText('Vendor onboarding')).toBeInTheDocument()
      expect(screen.queryByText('Invoice approve')).not.toBeInTheDocument()
    })

    await user.click(screen.getByText('Vendor onboarding'))
    expect(await screen.findByText('Designer for flow')).toBeInTheDocument()
  })

  it('creates a new draft and opens Designer shell', async () => {
    const user = userEvent.setup()
    const fetchMock = vi.fn(async (_input: RequestInfo | URL, init?: RequestInit) => {
      if (init?.method === 'POST') {
        return Response.json({
          id: '33333333-3333-3333-3333-333333333333',
          tenant_id: 'acme',
          name: 'Untitled flow',
          description: null,
          draft_graph: { nodes: [], edges: [] },
          latest_version: null,
        })
      }
      return Response.json([])
    })
    vi.stubGlobal('fetch', fetchMock as unknown as typeof fetch)

    renderHome()
    await user.click(await screen.findByRole('button', { name: '+ New flow' }))
    expect(await screen.findByText('Designer for flow')).toBeInTheDocument()
  })
})
