import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError } from '../api'
import { ApprovalsPage } from './ApprovalsPage'

const submitApprovalDecision = vi.fn()

vi.mock('../api', async () => {
  const actual = await vi.importActual<typeof import('../api')>('../api')
  return {
    ...actual,
    submitApprovalDecision: (...args: unknown[]) =>
      submitApprovalDecision(...args),
  }
})

describe('ApprovalsPage', () => {
  beforeEach(() => {
    submitApprovalDecision.mockReset()
  })

  it('shows Forbidden when Submit decision is denied by RBAC', async () => {
    const user = userEvent.setup()
    submitApprovalDecision.mockRejectedValue(
      new ApiError(403, '{"detail":{"message":"forbidden","permission":"approve"}}'),
    )

    render(<ApprovalsPage />)

    expect(
      screen.getByRole('heading', { name: 'Approve vendor for Globex' }),
    ).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Submit decision' }))

    expect(await screen.findByRole('alert')).toHaveTextContent('Forbidden')
    expect(submitApprovalDecision).toHaveBeenCalledWith(
      expect.objectContaining({
        taskId: 'demo-approve-vendor',
        decision: 'approve',
      }),
    )
  })
})