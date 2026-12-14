import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { INSERT_CATALOG } from './insertCatalog'
import { InsertNodePopover } from './InsertNodePopover'

describe('Insert Node popover (C2 US2)', () => {
  it('lists HTTP, Human approval, Split, Merge, Wait with icon/title/description', () => {
    render(
      <InsertNodePopover
        open
        anchor={{ x: 120, y: 80 }}
        onClose={() => {}}
        onSelect={() => {}}
      />,
    )

    expect(screen.getByTestId('insert-node-popover')).toBeInTheDocument()
    for (const item of INSERT_CATALOG) {
      const row = screen.getByTestId(`insert-catalog-${item.type}`)
      expect(row).toBeInTheDocument()
      expect(row).toHaveTextContent(item.title)
      expect(row).toHaveTextContent(item.description)
      expect(row).toHaveTextContent(item.icon)
    }
    expect(INSERT_CATALOG.map((i) => i.type)).toEqual([
      'HTTP',
      'Notify',
      'HumanApproval',
      'Split',
      'Merge',
      'Wait',
    ])
  })

  it('confirms insert when a catalog row is chosen', async () => {
    const user = userEvent.setup()
    const onSelect = vi.fn()
    render(
      <InsertNodePopover
        open
        anchor={{ x: 40, y: 40 }}
        onClose={() => {}}
        onSelect={onSelect}
      />,
    )

    await user.click(screen.getByTestId('insert-catalog-HTTP'))
    expect(onSelect).toHaveBeenCalledWith('HTTP')
  })
})
