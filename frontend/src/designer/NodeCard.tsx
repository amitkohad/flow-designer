import { Handle, Position, type Node, type NodeProps } from '@xyflow/react'
import { badgeForType, defaultSubtitle } from './nodeMeta'
import type { MergeSelectEligibility } from './graphModel'
import './NodeCard.css'

export type FlowNodeData = {
  title: string
  subtitle: string
  nodeType: string
  onDuplicate?: (id: string) => void
  onDelete?: (id: string) => void
  /** Active Merge SELECT NODES mode target id, if any. */
  selectMergeId?: string | null
  /** Eligibility when select mode is active for another Merge. */
  selectEligibility?: MergeSelectEligibility | null
  onStartSelectNodes?: (mergeId: string) => void
  onStopSelectNodes?: () => void
  onRouteToMerge?: (nodeId: string) => void
}

export type FlowCardNode = Node<FlowNodeData, 'flowCard'>

export function NodeCard({ id, data, selected }: NodeProps<FlowCardNode>) {
  const badge = badgeForType(data.nodeType)
  const subtitle = data.subtitle || defaultSubtitle(data.nodeType)
  const selectActive = Boolean(data.selectMergeId)
  const isSelectTarget = selectActive && data.selectMergeId === id
  const eligibility = selectActive ? data.selectEligibility : null

  const selectClass =
    isSelectTarget
      ? ' ff-node-card--select-target'
      : eligibility === 'eligible'
        ? ' ff-node-card--select-eligible'
        : eligibility === 'already_routed' || eligibility === 'ineligible'
          ? ' ff-node-card--select-ineligible'
          : ''

  const selectHint =
    eligibility === 'already_routed'
      ? 'Already routed'
      : eligibility === 'eligible'
        ? 'Click to route into Merge'
        : eligibility === 'ineligible' && data.nodeType === 'End'
          ? 'Will be removed after merge'
          : null

  const displaySubtitle = selectHint ?? subtitle

  return (
    <div
      className={`ff-node-card${selected ? ' ff-node-card--selected' : ''}${selectClass}`}
      data-testid="flow-node-card"
      data-node-type={data.nodeType}
      data-select-eligibility={eligibility ?? undefined}
      onClick={(event) => {
        if (eligibility === 'eligible') {
          event.stopPropagation()
          data.onRouteToMerge?.(id)
        }
      }}
    >
      {!selectActive ? (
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
      ) : null}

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
        <p className="ff-node-card__subtitle">{displaySubtitle}</p>

        {data.nodeType === 'Merge' && !selectActive ? (
          <button
            type="button"
            className="ff-node-card__select-btn nodrag nopan"
            data-testid="merge-select-nodes"
            onClick={(event) => {
              event.stopPropagation()
              event.preventDefault()
              data.onStartSelectNodes?.(id)
            }}
            onMouseDown={(event) => event.stopPropagation()}
            onPointerDown={(event) => event.stopPropagation()}
          >
            SELECT NODES
          </button>
        ) : null}

        {isSelectTarget ? (
          <button
            type="button"
            className="ff-node-card__select-btn ff-node-card__select-btn--stop nodrag nopan"
            data-testid="merge-stop-selecting"
            onClick={(event) => {
              event.stopPropagation()
              event.preventDefault()
              data.onStopSelectNodes?.()
            }}
            onMouseDown={(event) => event.stopPropagation()}
            onPointerDown={(event) => event.stopPropagation()}
          >
            STOP SELECTING NODES
          </button>
        ) : null}

        {eligibility === 'eligible' ? (
          <button
            type="button"
            className="ff-node-card__route-btn nodrag nopan"
            data-testid="route-to-merge"
            onClick={(event) => {
              event.stopPropagation()
              event.preventDefault()
              data.onRouteToMerge?.(id)
            }}
            onMouseDown={(event) => event.stopPropagation()}
            onPointerDown={(event) => event.stopPropagation()}
          >
            Route to Merge
          </button>
        ) : null}
      </div>
      <Handle type="source" position={Position.Bottom} />
    </div>
  )
}
