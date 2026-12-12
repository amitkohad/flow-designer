import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { DEFAULT_JOIN_POLICY } from './joinPolicy'
import { MergeJoinInspector } from './MergeJoinInspector'

describe('MergeJoinInspector (C5 US5)', () => {
  it('exposes Wait all / Wait any / N of M / Fail fast / Ignore failures / timeouts', async () => {
    const user = userEvent.setup()
    const onChange = vi.fn()

    render(
      <MergeJoinInspector
        mergeId="n-merge"
        title="Merge checks"
        inboundCount={3}
        policy={DEFAULT_JOIN_POLICY}
        onChange={onChange}
        onClose={vi.fn()}
      />,
    )

    expect(screen.getByTestId('merge-join-inspector')).toBeInTheDocument()
    expect(screen.getByText('Wait all')).toBeInTheDocument()
    expect(screen.getByText('Wait any')).toBeInTheDocument()
    expect(screen.getByText('N of M')).toBeInTheDocument()
    expect(screen.getByTestId('join-fail-fast')).toBeInTheDocument()
    expect(screen.getByTestId('join-ignore-failures')).toBeInTheDocument()
    expect(screen.getByTestId('join-per-branch-timeout')).toBeInTheDocument()
    expect(screen.getByTestId('join-overall-timeout')).toBeInTheDocument()

    await user.click(screen.getByLabelText(/Wait any/i))
    expect(onChange).toHaveBeenCalled()
    const anyCall = onChange.mock.calls.at(-1)?.[0]
    expect(anyCall.mode).toBe('wait_any')

    await user.click(screen.getByLabelText(/N of M/i))
    expect(onChange.mock.calls.at(-1)?.[0].mode).toBe('n_of_m')
    expect(screen.getByTestId('join-n-of-m')).toBeInTheDocument()

    await user.click(screen.getByTestId('join-fail-fast'))
    expect(onChange.mock.calls.at(-1)?.[0].fail_fast).toBe(true)

    await user.click(screen.getByTestId('join-ignore-failures'))
    expect(onChange.mock.calls.at(-1)?.[0].ignore_failures).toBe(true)

    await user.type(screen.getByTestId('join-per-branch-timeout'), '10')
    expect(
      onChange.mock.calls.some((call) => call[0].per_branch_timeout_seconds === 600),
    ).toBe(true)

    await user.type(screen.getByTestId('join-overall-timeout'), '30')
    expect(
      onChange.mock.calls.some((call) => call[0].overall_timeout_seconds === 1800),
    ).toBe(true)
  })
})
