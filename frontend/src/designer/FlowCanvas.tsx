import {
  Background,
  BackgroundVariant,
  Controls,
  MiniMap,
  ReactFlow,
  ReactFlowProvider,
  useEdgesState,
  useNodesState,
  type EdgeTypes,
  type NodeTypes,
} from '@xyflow/react'
import '@xyflow/react/dist/style.css'
import { useCallback, useEffect, useMemo, useState } from 'react'
import {
  deleteNode,
  displayNodeSubtitle,
  duplicateNode,
  getMergeJoinPolicy,
  inboundMergeCount,
  insertNodeOnEdge,
  mergeSelectEligibility,
  nodeTitle,
  routeNodeToMerge,
  updateMergeJoinPolicy,
  withDefaultPositions,
  type DraftGraph,
} from './graphModel'
import { InsertableEdge, type InsertableFlowEdge } from './InsertableEdge'
import { InsertNodePopover } from './InsertNodePopover'
import type { InsertableNodeType } from './insertCatalog'
import { MergeJoinInspector } from './MergeJoinInspector'
import { defaultSubtitle } from './nodeMeta'
import { NodeCard, type FlowCardNode } from './NodeCard'
import { SelectNodesBanner } from './SelectNodesBanner'
import './FlowCanvas.css'

const nodeTypes = {
  flowCard: NodeCard,
} satisfies NodeTypes

const edgeTypes = {
  insertable: InsertableEdge,
} satisfies EdgeTypes

type FlowCanvasProps = {
  graph: DraftGraph
  onGraphChange: (next: DraftGraph) => void
}

type DraftToFlowHandlers = {
  onDuplicate: (id: string) => void
  onDelete: (id: string) => void
  onOpenInsert: (edgeId: string, anchor: { x: number; y: number }) => void
  onStartSelectNodes: (mergeId: string) => void
  onStopSelectNodes: () => void
  onRouteToMerge: (nodeId: string) => void
  selectMergeId: string | null
}

function draftToFlow(
  graph: DraftGraph,
  handlers: DraftToFlowHandlers,
): { nodes: FlowCardNode[]; edges: InsertableFlowEdge[] } {
  const positioned = withDefaultPositions(graph)
  const mergeIds = new Set(
    positioned.nodes.filter((n) => n.type === 'Merge').map((n) => n.id),
  )
  const selectMergeId = handlers.selectMergeId

  const nodes: FlowCardNode[] = positioned.nodes.map((node) => ({
    id: node.id,
    type: 'flowCard',
    position: node.position ?? { x: 0, y: 0 },
    data: {
      title: nodeTitle(node),
      subtitle: displayNodeSubtitle(
        positioned,
        node,
        defaultSubtitle(node.type),
      ),
      nodeType: node.type,
      onDuplicate: handlers.onDuplicate,
      onDelete: handlers.onDelete,
      selectMergeId,
      selectEligibility: selectMergeId
        ? mergeSelectEligibility(positioned, selectMergeId, node.id)
        : null,
      onStartSelectNodes: handlers.onStartSelectNodes,
      onStopSelectNodes: handlers.onStopSelectNodes,
      onRouteToMerge: handlers.onRouteToMerge,
    },
  }))

  const edges: InsertableFlowEdge[] = positioned.edges.map((edge) => ({
    id: edge.id,
    source: edge.source,
    target: edge.target,
    type: 'insertable',
    data: {
      onOpenInsert: handlers.onOpenInsert,
      selectMode: Boolean(selectMergeId),
      mergeInbound: mergeIds.has(edge.target),
      ...(edge.pathLabel ? { pathLabel: edge.pathLabel } : {}),
    },
  }))
  return { nodes, edges }
}

function FlowCanvasInner({ graph, onGraphChange }: FlowCanvasProps) {
  const [insertEdgeId, setInsertEdgeId] = useState<string | null>(null)
  const [insertAnchor, setInsertAnchor] = useState<{ x: number; y: number } | null>(
    null,
  )
  const [selectMergeId, setSelectMergeId] = useState<string | null>(null)
  const [inspectedMergeId, setInspectedMergeId] = useState<string | null>(null)

  const handleDuplicate = useCallback(
    (id: string) => {
      if (selectMergeId) return
      onGraphChange(duplicateNode(graph, id))
    },
    [graph, onGraphChange, selectMergeId],
  )

  const handleDelete = useCallback(
    (id: string) => {
      if (selectMergeId) return
      if (inspectedMergeId === id) setInspectedMergeId(null)
      onGraphChange(deleteNode(graph, id))
    },
    [graph, onGraphChange, selectMergeId, inspectedMergeId],
  )

  const handleOpenInsert = useCallback(
    (edgeId: string, anchor: { x: number; y: number }) => {
      if (selectMergeId) return
      setInsertEdgeId(edgeId)
      setInsertAnchor(anchor)
    },
    [selectMergeId],
  )

  const handleCloseInsert = useCallback(() => {
    setInsertEdgeId(null)
    setInsertAnchor(null)
  }, [])

  const handleSelectInsert = useCallback(
    (type: InsertableNodeType) => {
      if (!insertEdgeId) return
      onGraphChange(insertNodeOnEdge(graph, insertEdgeId, type))
      setInsertEdgeId(null)
      setInsertAnchor(null)
    },
    [graph, insertEdgeId, onGraphChange],
  )

  const handleStartSelectNodes = useCallback((mergeId: string) => {
    setInsertEdgeId(null)
    setInsertAnchor(null)
    setInspectedMergeId(null)
    setSelectMergeId(mergeId)
  }, [])

  const handleStopSelectNodes = useCallback(() => {
    setSelectMergeId(null)
  }, [])

  const handleRouteToMerge = useCallback(
    (nodeId: string) => {
      if (!selectMergeId) return
      onGraphChange(routeNodeToMerge(graph, selectMergeId, nodeId))
      // Stay in select mode so additional branches can be routed (Figma).
    },
    [graph, onGraphChange, selectMergeId],
  )

  const handlers = useMemo(
    () => ({
      onDuplicate: handleDuplicate,
      onDelete: handleDelete,
      onOpenInsert: handleOpenInsert,
      onStartSelectNodes: handleStartSelectNodes,
      onStopSelectNodes: handleStopSelectNodes,
      onRouteToMerge: handleRouteToMerge,
      selectMergeId,
    }),
    [
      handleDuplicate,
      handleDelete,
      handleOpenInsert,
      handleStartSelectNodes,
      handleStopSelectNodes,
      handleRouteToMerge,
      selectMergeId,
    ],
  )

  const initial = useMemo(
    () => draftToFlow(graph, handlers),
    // Recreate when graph identity/content or select mode changes.
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [graph, selectMergeId],
  )

  const [nodes, setNodes, onNodesChange] = useNodesState(initial.nodes)
  const [edges, setEdges, onEdgesChange] = useEdgesState(initial.edges)

  useEffect(() => {
    const next = draftToFlow(graph, handlers)
    setNodes(next.nodes)
    setEdges(next.edges)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [graph, selectMergeId])

  // Drop select mode / inspector if the Merge was deleted.
  useEffect(() => {
    const mergeStillThere = (id: string | null) =>
      Boolean(id && graph.nodes.some((n) => n.id === id && n.type === 'Merge'))
    if (selectMergeId && !mergeStillThere(selectMergeId)) {
      setSelectMergeId(null)
    }
    if (inspectedMergeId && !mergeStillThere(inspectedMergeId)) {
      setInspectedMergeId(null)
    }
  }, [graph, selectMergeId, inspectedMergeId])

  const inspectedMerge = useMemo(() => {
    if (!inspectedMergeId) return null
    return (
      graph.nodes.find(
        (n) => n.id === inspectedMergeId && n.type === 'Merge',
      ) ?? null
    )
  }, [graph, inspectedMergeId])

  return (
    <div className="ff-flow-canvas-layout" data-testid="flow-canvas-layout">
      <div
        className={`ff-flow-canvas${selectMergeId ? ' ff-flow-canvas--selecting' : ''}`}
        data-testid="flow-canvas"
        data-select-mode={selectMergeId ? 'true' : 'false'}
        aria-label="Flow designer canvas"
      >
        <SelectNodesBanner
          open={Boolean(selectMergeId)}
          onCancel={handleStopSelectNodes}
        />
        <ReactFlow
          nodes={nodes}
          edges={edges}
          onNodesChange={onNodesChange}
          onEdgesChange={onEdgesChange}
          nodeTypes={nodeTypes}
          edgeTypes={edgeTypes}
          fitView
          fitViewOptions={{ padding: 0.2 }}
          minZoom={0.35}
          maxZoom={1.75}
          proOptions={{ hideAttribution: true }}
          nodesDraggable={!selectMergeId}
          nodesConnectable={false}
          onNodeClick={(_event, node) => {
            if (selectMergeId) return
            const draftNode = graph.nodes.find((n) => n.id === node.id)
            if (draftNode?.type === 'Merge') {
              setInspectedMergeId(node.id)
            } else {
              setInspectedMergeId(null)
            }
          }}
          onPaneClick={() => {
            handleCloseInsert()
            if (!selectMergeId) setInspectedMergeId(null)
          }}
        >
          <Background
            id="dotted-grid"
            variant={BackgroundVariant.Dots}
            gap={18}
            size={1.4}
            color={selectMergeId ? '#5a574f' : '#c9c4bb'}
            data-testid="dotted-grid"
          />
          <Controls showInteractive={false} />
          <MiniMap pannable zoomable />
        </ReactFlow>
        <InsertNodePopover
          open={insertEdgeId != null}
          anchor={insertAnchor}
          onClose={handleCloseInsert}
          onSelect={handleSelectInsert}
        />
      </div>
      {inspectedMerge && !selectMergeId ? (
        <MergeJoinInspector
          mergeId={inspectedMerge.id}
          title={nodeTitle(inspectedMerge)}
          inboundCount={inboundMergeCount(graph, inspectedMerge.id)}
          policy={getMergeJoinPolicy(inspectedMerge)}
          onChange={(next) =>
            onGraphChange(
              updateMergeJoinPolicy(graph, inspectedMerge.id, next),
            )
          }
          onClose={() => setInspectedMergeId(null)}
        />
      ) : null}
    </div>
  )
}

export function FlowCanvas(props: FlowCanvasProps) {
  return (
    <ReactFlowProvider>
      <FlowCanvasInner {...props} />
    </ReactFlowProvider>
  )
}
