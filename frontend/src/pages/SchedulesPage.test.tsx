import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { AppShell } from '../components/AppShell'
import { SchedulesPage } from './SchedulesPage'

const publishedFlows = [
  {
    id: '11111111-1111-1111-1111-111111111111',
    tenant_id: 'acme',
    name: 'Nightly sync',
    description: null,
    status: 'published' as const,
    latest_version: 1,
    updated_at: new Date().toISOString(),
  },
]

function renderSchedules() {
  return render(
    <MemoryRouter initialEntries={['/schedules']}>
      <Routes>
        <Route element={<AppShell />}>
          <Route path="/schedules" element={<SchedulesPage />} />
        </Route>
      </Routes>
    </MemoryRouter>,
  )
}

describe('Schedules page (E1)', () => {
  afterEach(() => {
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
  })

  it('opens New schedule with Skip overlap and shows next-fire preview', async () => {
    const user = userEvent.setup()
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input)
      if (url.includes('/api/schedules/preview') && init?.method === 'POST') {
        return Response.json({
          timezone: 'Asia/Kolkata',
          hour: 2,
          minute: 0,
          overlap: 'skip',
          overlap_policy: 'SKIP',
          next_action_times: [
            '2026-12-15T02:00:00+05:30',
            '2026-12-16T02:00:00+05:30',
          ],
        })
      }
      if (url.includes('/api/schedules') && (!init?.method || init.method === 'GET')) {
        return Response.json([])
      }
      if (url.includes('/api/flows')) {
        return Response.json(publishedFlows)
      }
      return Response.json({ detail: `unexpected ${url}` }, { status: 500 })
    })
    vi.stubGlobal('fetch', fetchMock as unknown as typeof fetch)

    renderSchedules()

    expect(screen.getByRole('heading', { name: 'Schedules' })).toBeInTheDocument()
    await waitFor(() => {
      expect(screen.getByRole('button', { name: '+ New schedule' })).toBeInTheDocument()
    })

    await user.click(screen.getByRole('button', { name: '+ New schedule' }))

    expect(screen.getByRole('heading', { name: 'New schedule' })).toBeInTheDocument()
    expect(
      screen.getByRole('option', { name: 'Skip if previous running' }),
    ).toBeInTheDocument()
    expect(screen.getByDisplayValue('Asia/Kolkata')).toBeInTheDocument()

    await waitFor(() => {
      expect(screen.getByText(/Overlap maps to Temporal/i)).toBeInTheDocument()
      expect(screen.getByText('SKIP')).toBeInTheDocument()
    })

    const createBtn = screen.getByRole('button', { name: 'Create schedule' })
    expect(createBtn).toBeInTheDocument()
  })

  it('creates a schedule and shows Temporal next fires', async () => {
    const user = userEvent.setup()
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input)
      if (url.includes('/api/schedules/preview') && init?.method === 'POST') {
        return Response.json({
          timezone: 'Asia/Kolkata',
          hour: 2,
          minute: 0,
          overlap: 'skip',
          overlap_policy: 'SKIP',
          next_action_times: ['2026-12-15T02:00:00+05:30'],
        })
      }
      if (url.includes('/api/schedules') && init?.method === 'POST') {
        return Response.json({
          schedule_id: 'ff-nightly-sync-abc',
          name: 'Nightly sync',
          tenant_id: 'acme',
          flow_id: publishedFlows[0].id,
          flow_version: 1,
          timezone: 'Asia/Kolkata',
          hour: 2,
          minute: 0,
          overlap: 'skip',
          overlap_policy: 'SKIP',
          paused: false,
          next_action_times: ['2026-12-15T02:00:00+05:30'],
        }, { status: 201 })
      }
      if (url.includes('/api/schedules')) {
        return Response.json([])
      }
      if (url.includes('/api/flows')) {
        return Response.json(publishedFlows)
      }
      return Response.json({ detail: `unexpected ${url}` }, { status: 500 })
    })
    vi.stubGlobal('fetch', fetchMock as unknown as typeof fetch)

    renderSchedules()
    await user.click(await screen.findByRole('button', { name: '+ New schedule' }))
    await user.click(screen.getByRole('button', { name: 'Create schedule' }))

    await waitFor(() => {
      expect(screen.getByText(/Created Nightly sync/i)).toBeInTheDocument()
      expect(screen.getByText('ff-nightly-sync-abc')).toBeInTheDocument()
    })

    const createCall = fetchMock.mock.calls.find(
      ([url, init]) =>
        String(url).includes('/api/schedules') &&
        !String(url).includes('/preview') &&
        (init as RequestInit | undefined)?.method === 'POST',
    )
    expect(createCall).toBeTruthy()
    const body = JSON.parse(String((createCall![1] as RequestInit).body))
    expect(body.timezone).toBe('Asia/Kolkata')
    expect(body.hour).toBe(2)
    expect(body.overlap).toBe('skip')
    expect(body.flow_version).toBe(1)
  })
})
