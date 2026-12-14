import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { DesignerShell } from './DesignerShell'

const publishedFlow = {
  id: '11111111-1111-1111-1111-111111111111',
  tenant_id: 'acme',
  name: 'Vendor onboarding',
  description: null,
  draft_graph: { nodes: [], edges: [] },
  latest_version: 2,
}

function renderDesigner() {
  return render(
    <MemoryRouter initialEntries={[`/flows/${publishedFlow.id}`]}>
      <Routes>
        <Route path="/flows/:flowId" element={<DesignerShell />} />
        <Route path="/flows" element={<div>Flows home</div>} />
      </Routes>
    </MemoryRouter>,
  )
}

describe('Designer Run now (B3)', () => {
  afterEach(() => {
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
  })

  it('starts a Workflow with inputs when Run now is clicked', async () => {
    const user = userEvent.setup()
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input)
      const method = (init?.method ?? 'GET').toUpperCase()
      if (url.includes('/triggers/webhook') && method === 'GET') {
        return new Response('Webhook not configured', { status: 404 })
      }
      if (url.includes('/run-now') && method === 'POST') {
        const body = JSON.parse(String(init?.body ?? '{}')) as {
          inputs?: Record<string, unknown>
        }
        expect(body.inputs).toEqual({ vendor: 'acme' })
        return Response.json({
          status: 'started',
          workflow_id: 'wf-demo-1',
          run_id: 'run-1',
          flow_id: publishedFlow.id,
          flow_version: 2,
          trigger: 'run_now',
        })
      }
      if (
        url.includes(`/api/flows/${publishedFlow.id}`) &&
        !url.includes('/triggers/') &&
        !url.includes('/versions') &&
        !url.includes('/run-now') &&
        method === 'GET'
      ) {
        return Response.json(publishedFlow)
      }
      return new Response(`unexpected ${method} ${url}`, { status: 500 })
    })
    vi.stubGlobal('fetch', fetchMock as unknown as typeof fetch)

    renderDesigner()
    await waitFor(() => {
      expect(screen.getByRole('button', { name: 'Run now' })).toBeEnabled()
    })

    const textarea = screen.getByLabelText('Run inputs JSON')
    await user.clear(textarea)
    await user.click(textarea)
    // userEvent treats `{` as keyboard descriptors; set value directly.
    textarea.focus()
    Object.getOwnPropertyDescriptor(window.HTMLTextAreaElement.prototype, 'value')!
      .set!.call(textarea, '{"vendor":"acme"}')
    textarea.dispatchEvent(new Event('input', { bubbles: true }))
    await user.click(screen.getByRole('button', { name: 'Run now' }))

    expect(
      await screen.findByText(/Started v2 · wf-demo-1/),
    ).toBeInTheDocument()
  })
})

const draftWithNodes = {
  id: '22222222-2222-2222-2222-222222222222',
  tenant_id: 'acme',
  name: 'Vendor onboarding',
  description: null,
  draft_graph: {
    nodes: [
      {
        id: 'n-manual',
        type: 'Manual',
        position: { x: 280, y: 40 },
        data: { label: 'Manual start', subtitle: 'Trigger from UI or API' },
      },
      {
        id: 'n-http',
        type: 'HTTP',
        position: { x: 280, y: 160 },
        data: {
          label: 'Lookup vendor',
          subtitle: 'Execute HTTP Activity',
          method: 'GET',
          url: 'https://example.test/vendors',
        },
      },
      {
        id: 'n-end',
        type: 'End',
        position: { x: 280, y: 280 },
        data: { label: 'Workflow End', subtitle: 'Terminal step' },
      },
    ],
    edges: [
      { id: 'e1', source: 'n-manual', target: 'n-http' },
      { id: 'e2', source: 'n-http', target: 'n-end' },
    ],
  },
  latest_version: null,
}

describe('Designer chrome (C1 US1)', () => {
  afterEach(() => {
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
  })

  it('renders dotted grid and rounded node cards for a flow draft', async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input)
      const method = (init?.method ?? 'GET').toUpperCase()
      if (url.includes('/triggers/webhook') && method === 'GET') {
        return new Response('Webhook not configured', { status: 404 })
      }
      if (
        url.includes(`/api/flows/${draftWithNodes.id}`) &&
        !url.includes('/triggers/') &&
        method === 'GET'
      ) {
        return Response.json(draftWithNodes)
      }
      return new Response(`unexpected ${method} ${url}`, { status: 500 })
    })
    vi.stubGlobal('fetch', fetchMock as unknown as typeof fetch)

    render(
      <MemoryRouter initialEntries={[`/flows/${draftWithNodes.id}`]}>
        <Routes>
          <Route path="/flows/:flowId" element={<DesignerShell />} />
        </Routes>
      </MemoryRouter>,
    )

    expect(await screen.findByTestId('designer-shell')).toBeInTheDocument()
    expect(await screen.findByTestId('flow-canvas')).toBeInTheDocument()
    await waitFor(() => {
      expect(screen.getAllByTestId('flow-node-card').length).toBeGreaterThanOrEqual(3)
    })
    expect(screen.getByText('Manual start')).toBeInTheDocument()
    expect(screen.getByText('Lookup vendor')).toBeInTheDocument()
    expect(screen.getByText('TRIGGER')).toBeInTheDocument()
    expect(document.querySelector('.react-flow__background')).not.toBeNull()
  })
})

describe('Designer Split paths (C3 US3)', () => {
  it('renders Split and horizontal Path A/B/C branch cards offline', async () => {
    render(
      <MemoryRouter initialEntries={['/flows/demo-split']}>
        <Routes>
          <Route path="/flows/:flowId" element={<DesignerShell />} />
        </Routes>
      </MemoryRouter>,
    )

    expect(await screen.findByTestId('flow-canvas')).toBeInTheDocument()
    await waitFor(() => {
      expect(screen.getByText('Split')).toBeInTheDocument()
    })
    // EdgeLabelRenderer pills need measured RF layout; assert branch cards here.
    // PATH A/B/C pill rendering is covered in InsertableEdge.test.tsx.
    expect(screen.getByText('Path A')).toBeInTheDocument()
    expect(screen.getByText('Path B')).toBeInTheDocument()
    expect(screen.getByText('Path C')).toBeInTheDocument()
  })
})

describe('Designer version history (I2)', () => {
  afterEach(() => {
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
  })

  it('lists prior flow_versions with changelog and actor', async () => {
    const user = userEvent.setup()
    const historyFlow = {
      ...publishedFlow,
      latest_version: 4,
    }
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input)
      const method = (init?.method ?? 'GET').toUpperCase()
      if (url.includes('/triggers/webhook') && method === 'GET') {
        return new Response('Webhook not configured', { status: 404 })
      }
      if (url.includes('/versions') && method === 'GET') {
        return Response.json([
          {
            version: 4,
            changelog: 'v4 notes',
            published_by: 'publisher-4',
            published_at: '2026-12-14T10:00:00Z',
            content_hash: 'abcd',
          },
          {
            version: 3,
            changelog: 'v3 notes',
            published_by: 'publisher-3',
            published_at: '2026-12-13T10:00:00Z',
            content_hash: 'efgh',
          },
        ])
      }
      if (
        url.includes(`/api/flows/${historyFlow.id}`) &&
        !url.includes('/triggers/') &&
        !url.includes('/versions') &&
        method === 'GET'
      ) {
        return Response.json(historyFlow)
      }
      return new Response(`unexpected ${method} ${url}`, { status: 500 })
    })
    vi.stubGlobal('fetch', fetchMock as unknown as typeof fetch)

    renderDesigner()
    await waitFor(() => {
      expect(screen.getByRole('button', { name: 'Version history' })).toBeEnabled()
    })
    await user.click(screen.getByRole('button', { name: 'Version history' }))

    expect(await screen.findByText('v4')).toBeInTheDocument()
    expect(screen.getByText('v4 notes')).toBeInTheDocument()
    expect(screen.getByText(/publisher-4/)).toBeInTheDocument()
    expect(screen.getByText('v3')).toBeInTheDocument()
  })
})

describe('Designer Merge SELECT NODES (C4 US4)', () => {
  it('enters select mode with banner, dim, STOP cancel; routes Sanctions', async () => {
    const user = userEvent.setup()
    render(
      <MemoryRouter initialEntries={['/flows/demo-merge']}>
        <Routes>
          <Route path="/flows/:flowId" element={<DesignerShell />} />
        </Routes>
      </MemoryRouter>,
    )

    expect(await screen.findByTestId('flow-canvas')).toBeInTheDocument()
    expect(await screen.findByText('Merge checks')).toBeInTheDocument()
    expect(screen.getByText('Merges 1 branches together')).toBeInTheDocument()

    await user.click(screen.getByTestId('merge-select-nodes'))

    expect(await screen.findByTestId('select-nodes-banner')).toBeInTheDocument()
    expect(screen.getByText('Pick a Node to Route to…')).toBeInTheDocument()
    expect(screen.getByTestId('flow-canvas')).toHaveAttribute(
      'data-select-mode',
      'true',
    )
    expect(screen.getByTestId('merge-stop-selecting')).toBeInTheDocument()

    // Cancel via STOP SELECTING NODES.
    await user.click(screen.getByTestId('merge-stop-selecting'))
    expect(screen.queryByTestId('select-nodes-banner')).not.toBeInTheDocument()
    expect(screen.getByTestId('flow-canvas')).toHaveAttribute(
      'data-select-mode',
      'false',
    )

    // Re-enter and route Sanctions → Merge (orphan End cleanup + subtitle).
    await user.click(screen.getByTestId('merge-select-nodes'))
    expect(await screen.findByTestId('select-nodes-banner')).toBeInTheDocument()

    const sanctions = screen.getByText('Sanctions screen').closest(
      '[data-testid="flow-node-card"]',
    )
    expect(sanctions).not.toBeNull()
    const routeBtn = sanctions!.querySelector(
      '[data-testid="route-to-merge"]',
    ) as HTMLButtonElement | null
    // Route button appears on eligible hover styles; click the card itself.
    if (routeBtn) {
      await user.click(routeBtn)
    } else {
      await user.click(sanctions!)
    }

    await waitFor(() => {
      expect(screen.getByText('Merges 2 branches together')).toBeInTheDocument()
    })
    // Credit (pre-routed) + Sanctions (just routed) both show already-routed hint.
    expect(screen.getAllByText('Already routed').length).toBeGreaterThanOrEqual(2)
  })
})
