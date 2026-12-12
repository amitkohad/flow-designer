import { Handle, Position, type Node, type NodeProps } from '@xyflow/react'
import { badgeForType, defaultSubtitle } from './nodeMeta'
import './NodeCard.css'

export type FlowNodeData = {
  title: string
  subtitle: string
  nodeType: string
  onDuplicate?: (id: string) => void
  onDelete?: (id: string) => void
}

export type FlowCardNode = Node<FlowNodeData, 'flowCard'>

export function NodeCard({ id, data, selected }: NodeProps<FlowCardNode>) {
  const badge = badgeForType(data.nodeType)
  const subtitle = data.subtitle || defaultSubtitle(data.nodeType)

  return (
    <div
      className={`ff-node-card${selected ? ' ff-node-card--selected' : ''}`}
      data-testid="flow-node-card"
      data-node-type={data.nodeType}
    >
      <div
        className="ff-node-card__actions nodrag nopan"
        data-testid="node-hover-actions"
      >
        <button
          type="button"
          className="ff-node-card__action nodrag nopan"
          aria-label={`Duplicate ${data.title}`}
          data-testid="node-dup"
          onClick={(event) => {
            event.stopPropagation()
            event.preventDefault()
            data.onDuplicate?.(id)
          }}
          onMouseDown={(event) => event.stopPropagation()}
          onPointerDown={(event) => event.stopPropagation()}
        >
          Dup
        </button>
        <button
          type="button"
          className="ff-node-card__action ff-node-card__action--danger nodrag nopan"
          aria-label={`Delete ${data.title}`}
          data-testid="node-del"
          onClick={(event) => {
            event.stopPropagation()
            event.preventDefault()
            data.onDelete?.(id)
          }}
          onMouseDown={(event) => event.stopPropagation()}
          onPointerDown={(event) => event.stopPropagation()}
        >
          Del
        </button>
      </div>

      <Handle type="target" position={Position.Top} />
      <div className="ff-node-card__body">
        <div className="ff-node-card__row">
          <p className="ff-node-card__title">{data.title}</p>
          <span
            className="ff-node-card__badge"
            data-testid="node-type-badge"
            style={{ background: badge.background, color: badge.color }}
          >
            <span
              className="ff-node-card__badge-dot"
              style={{ background: badge.dot }}
              aria-hidden
            />
            {badge.label}
          </span>
        </div>
        <p className="ff-node-card__subtitle">{subtitle}</p>
      </div>
      <Handle type="source" position={Position.Bottom} />
    </div>
  )
}
