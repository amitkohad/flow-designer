import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError, type HumanTask } from '../api'
import { ApprovalsPage } from './ApprovalsPage'

const listApprovals = vi.fn()
const getApproval = vi.fn()
const submitApprovalDecision = vi.fn()

vi.mock('../api', async () => {
  const actual = await vi.importActual<typeof import('../api')>('../api')
  return {
    ...actual,
    listApprovals: (...args: unknown[]) => listApprovals(...args),
    getApproval: (...args: unknown[]) => getApproval(...args),
    submitApprovalDecision: (...args: unknown[]) =>
      submitApprovalDecision(...args),
  }
})

const openTask: HumanTask = {
  id: '11111111-1111-1111-1111-111111111111',
  tenant_id: 'acme',
  workflow_id: 'wf-approve-vendor',
  run_id: 'run-1',
  flow_id: 'flow-globex',
  flow_version: '4',
  node_id: 'n-approve',
  label: 'Approve vendor for Globex',
  status: 'open',
  assignees: ['finance@acme.test'],
  created_at: '2026-12-14T10:00:00Z',
  completed_at: null,
  decision: null,
}

describe('ApprovalsPage', () => {
  beforeEach(() => {
    listApprovals.mockReset()
    getApproval.mockReset()
    submitApprovalDecision.mockReset()
    listApprovals.mockResolvedValue([openTask])
    getApproval.mockResolvedValue(openTask)
  })

  it('lists open approval with run context', async () => {
    render(<ApprovalsPage />)

    expect(
      await screen.findByRole('heading', { name: 'Approve vendor for Globex' }),
    ).toBeInTheDocument()
    expect(
      screen.getByText(/flow flow-globex · v4 · run wf-approve-vendor/),
    ).toBeInTheDocument()
    expect(screen.getByText('finance@acme.test')).toBeInTheDocument()
  })

  it('shows Forbidden when Submit decision is denied by RBAC', async () => {
    const user = userEvent.setup()
    submitApprovalDecision.mockRejectedValue(
      new ApiError(
        403,
        '{"detail":{"message":"forbidden","permission":"approve"}}',
      ),
    )

    render(<ApprovalsPage />)
    await screen.findByRole('heading', { name: 'Approve vendor for Globex' })

    await user.click(screen.getByRole('button', { name: 'Submit decision' }))

    expect(await screen.findByRole('alert')).toHaveTextContent('Forbidden')
    expect(submitApprovalDecision).toHaveBeenCalledWith(
      expect.objectContaining({
        taskId: openTask.id,
        decision: 'approve',
      }),
    )
  })

  it('confirms when Approve + note Update succeeds', async () => {
    const user = userEvent.setup()
    submitApprovalDecision.mockResolvedValue({
      status: 'accepted',
      task_id: openTask.id,
      decision: 'approve',
      actor: 'finance@acme.test',
      note: 'Looks good',
      workflow_id: openTask.workflow_id,
      update: { status: 'accepted' },
    })
    const completed: HumanTask = {
      ...openTask,
      status: 'completed',
      completed_at: '2026-12-14T10:05:00Z',
      decision: {
        id: 'd1',
        actor_id: 'finance@acme.test',
        decision: 'approve',
        note: 'Looks good',
        update_id: 'upd-1',
        decided_at: '2026-12-14T10:05:00Z',
      },
    }
    listApprovals
      .mockResolvedValueOnce([openTask])
      .mockResolvedValueOnce([completed])
    getApproval
      .mockResolvedValueOnce(openTask)
      .mockResolvedValueOnce(completed)

    render(<ApprovalsPage />)
    await screen.findByRole('heading', { name: 'Approve vendor for Globex' })

    await user.type(
      screen.getByPlaceholderText(/Optional note/),
      'Looks good',
    )
    await user.click(screen.getByRole('button', { name: 'Submit decision' }))

    expect(
      await screen.findByText(/Temporal Update accepted/),
    ).toBeInTheDocument()
    await waitFor(() => {
      expect(submitApprovalDecision).toHaveBeenCalledWith(
        expect.objectContaining({
          taskId: openTask.id,
          decision: 'approve',
          note: 'Looks good',
        }),
      )
    })
  })
})
