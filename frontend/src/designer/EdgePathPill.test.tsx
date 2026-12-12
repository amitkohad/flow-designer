import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { EdgePathPill } from './EdgePathPill'

describe('EdgePathPill (C3 US3)', () => {
  it('renders PATH A/B/C labels for Split BranchEdges', () => {
    const { rerender } = render(<EdgePathPill label="PATH A" />)
    expect(screen.getByTestId('edge-path-pill')).toHaveTextContent('PATH A')

    rerender(<EdgePathPill label="PATH B" />)
    expect(screen.getByTestId('edge-path-pill')).toHaveTextContent('PATH B')

    rerender(<EdgePathPill label="PATH C" />)
    expect(screen.getByTestId('edge-path-pill')).toHaveTextContent('PATH C')
  })
})
