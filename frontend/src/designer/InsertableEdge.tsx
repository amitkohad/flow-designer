import {
  BaseEdge,
  EdgeLabelRenderer,
  getSmoothStepPath,
  type Edge,
  type EdgeProps,
} from '@xyflow/react'
import { EdgePathPill } from './EdgePathPill'
import './InsertableEdge.css'

export type InsertableEdgeData = {
  onOpenInsert?: (edgeId: string, anchor: { x: number; y: number }) => void
  /** BranchEdge path pill (PATH A / B / C) when leaving a Split. */
  pathLabel?: string
}

export type InsertableFlowEdge = Edge<InsertableEdgeData, 'insertable'>

export function InsertableEdge({
  id,
  sourceX,
  sourceY,
  targetX,
  targetY,
  sourcePosition,
  targetPosition,
  style,
  markerEnd,
  data,
}: EdgeProps<InsertableFlowEdge>) {
  const [edgePath, labelX, labelY] = getSmoothStepPath({
    sourceX,
    sourceY,
    sourcePosition,
    targetX,
    targetY,
    targetPosition,
  })

  const pathLabel =
    typeof data?.pathLabel === 'string' && data.pathLabel.trim()
      ? data.pathLabel.trim()
      : null

  return (
    <>
      <BaseEdge path={edgePath} markerEnd={markerEnd} style={style} />
      <EdgeLabelRenderer>
        <div
          className={`ff-edge-insert nodrag nopan${pathLabel ? ' ff-edge-insert--path' : ''}`}
          data-testid="edge-insert-anchor"
          data-edge-id={id}
          data-path-label={pathLabel ?? undefined}
          style={{
            transform: `translate(-50%, -50%) translate(${labelX}px, ${labelY}px)`,
          }}
        >
          {pathLabel ? <EdgePathPill label={pathLabel} /> : null}
          <button
            type="button"
            className="ff-edge-insert__btn nodrag nopan"
            aria-label={`Insert node on edge ${id}`}
            data-testid="edge-insert-plus"
            onClick={(event) => {
              event.stopPropagation()
              event.preventDefault()
              const rect = (
                event.currentTarget as HTMLButtonElement
              ).getBoundingClientRect()
              data?.onOpenInsert?.(id, {
                x: rect.left + rect.width / 2,
                y: rect.top + rect.height / 2,
              })
            }}
            onMouseDown={(event) => event.stopPropagation()}
            onPointerDown={(event) => event.stopPropagation()}
          >
            +
          </button>
        </div>
      </EdgeLabelRenderer>
    </>
  )
}
