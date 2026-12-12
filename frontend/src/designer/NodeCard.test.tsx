import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { ReactFlowProvider, type NodeProps } from '@xyflow/react'
import { describe, expect, it, vi } from 'vitest'
import { NodeCard, type FlowCardNode } from './NodeCard'

function renderCard(
  overrides: Partial<FlowCardNode['data']> = {},
  selected = false,
) {
  const onDuplicate = vi.fn()
  const onDelete = vi.fn()
  const props = {
    id: 'n1',
    type: 'flowCard',
    data: {
      title: 'Lookup vendor',
      subtitle: 'Execute HTTP Activity',
      nodeType: 'HTTP',
      onDuplicate,
      onDelete,
      ...overrides,
    },
    selected,
    dragging: false,
    zIndex: 1,
    selectable: true,
    deletable: true,
    draggable: true,
    isConnectable: true,
    positionAbsoluteX: 0,
    positionAbsoluteY: 0,
  } as NodeProps<FlowCardNode>

  render(
    <ReactFlowProvider>
      <NodeCard {...props} />
    </ReactFlowProvider>,
  )

  return { onDuplicate, onDelete }
}

describe('NodeCard (C1 chrome)', () => {
  it('renders title, subtitle, and colored type badge', () => {
    renderCard()
    expect(screen.getByText('Lookup vendor')).toBeInTheDocument()
    expect(screen.getByText('Execute HTTP Activity')).toBeInTheDocument()
    expect(screen.getByTestId('node-type-badge')).toHaveTextContent('HTTP')
  })

  it('fires Dup and Del hover actions', async () => {
    const user = userEvent.setup()
    const { onDuplicate, onDelete } = renderCard()

    const dups = screen.getAllByTestId('node-dup')
    const dels = screen.getAllByTestId('node-del')
    await user.click(dups[0])
    await user.click(dels[0])

    expect(onDuplicate).toHaveBeenCalledWith('n1')
    expect(onDelete).toHaveBeenCalledWith('n1')
  })
})
