import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { AppShell } from '../components/AppShell'
import { ConnectorsCatalog } from './ConnectorsCatalog'

const sampleCatalog = [
  {
    type: 'http',
    title: 'HTTP',
    description: 'Outbound HTTP requests',
    activity_name: 'http_request',
    auth_mode: 'credentials' as const,
    auth_status: 'not_configured' as const,
    instance_id: null,
    secret_ref: null,
    has_secret: false,
    config: {},
    fields: [
      {
        key: 'auth_header_name',
        label: 'Header name',
        secret: false,
        input: 'text' as const,
        required: false,
        placeholder: 'Authorization',
      },
      {
        key: 'auth_header_value',
        label: 'Header value',
        secret: true,
        input: 'password' as const,
        required: true,
        placeholder: 'Bearer …',
      },
    ],
  },
  {
    type: 'webhook',
    title: 'Webhook',
    description: 'Inbound webhook',
    activity_name: 'webhook_inbound',
    auth_mode: 'optional' as const,
    auth_status: 'not_configured' as const,
    instance_id: null,
    secret_ref: null,
    has_secret: false,
    config: {},
    fields: [],
  },
  {
    type: 'email_slack',
    title: 'Email / Slack notify',
    description: 'Notify Activity',
    activity_name: 'notify',
    auth_mode: 'credentials' as const,
    auth_status: 'not_configured' as const,
    instance_id: null,
    secret_ref: null,
    has_secret: false,
    config: {},
    fields: [],
  },
  {
    type: 'python_sandbox',
    title: 'Python sandbox',
    description: 'Sandboxed Script',
    activity_name: 'python_sandbox',
    auth_mode: 'none' as const,
    auth_status: 'not_required' as const,
    instance_id: null,
    secret_ref: null,
    has_secret: false,
    config: {},
    fields: [],
  },
]

function renderCatalog() {
  return render(
    <MemoryRouter initialEntries={['/connectors']}>
      <Routes>
        <Route element={<AppShell />}>
          <Route path="/connectors" element={<ConnectorsCatalog />} />
        </Route>
      </Routes>
    </MemoryRouter>,
  )
}

describe('Connectors catalog (G1)', () => {
  afterEach(() => {
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
  })

  it('lists MVP pack with configure actions and auth status', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => Response.json(sampleCatalog)) as unknown as typeof fetch,
    )

    renderCatalog()

    expect(screen.getByRole('link', { name: 'Connectors' })).toBeInTheDocument()

    await waitFor(() => {
      expect(screen.getByText('HTTP')).toBeInTheDocument()
    })

    expect(screen.getByText('Webhook')).toBeInTheDocument()
    expect(screen.getByText('Email / Slack notify')).toBeInTheDocument()
    expect(screen.getByText('Python sandbox')).toBeInTheDocument()
    expect(screen.getAllByRole('button', { name: 'Configure' })).toHaveLength(4)
    expect(screen.getAllByText('Not configured').length).toBeGreaterThanOrEqual(1)
    expect(screen.getByText('No auth required')).toBeInTheDocument()
  })

  it('saves credentials via configure and shows configured status', async () => {
    const user = userEvent.setup()
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input)
      if (url.includes('/configure') && init?.method === 'PUT') {
        const configured = {
          ...sampleCatalog[0],
          auth_status: 'configured',
          has_secret: true,
          secret_ref: 'aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa',
          instance_id: 'bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb',
          config: { auth_header_name: 'Authorization' },
        }
        return Response.json(configured)
      }
      return Response.json(sampleCatalog)
    })
    vi.stubGlobal('fetch', fetchMock as unknown as typeof fetch)

    renderCatalog()
    await waitFor(() => {
      expect(screen.getByText('HTTP')).toBeInTheDocument()
    })

    await user.click(screen.getAllByRole('button', { name: 'Configure' })[0])
    expect(screen.getByRole('dialog')).toBeInTheDocument()
    expect(screen.getByText(/secrets stay out of Temporal/i)).toBeInTheDocument()

    await user.type(screen.getByLabelText(/Header name/i), 'Authorization')
    await user.type(screen.getByLabelText(/Header value/i), 'Bearer secret-token')
    await user.click(screen.getByRole('button', { name: 'Save credentials' }))

    await waitFor(() => {
      expect(screen.getByText('Configured')).toBeInTheDocument()
    })

    const configureCall = fetchMock.mock.calls.find(([url, init]) =>
      String(url).includes('/http/configure') && (init as RequestInit)?.method === 'PUT',
    )
    expect(configureCall).toBeTruthy()
    const body = JSON.parse(String((configureCall?.[1] as RequestInit).body))
    expect(body.credentials.auth_header_value).toBe('Bearer secret-token')
    expect(screen.queryByDisplayValue('Bearer secret-token')).not.toBeInTheDocument()
  })
})
