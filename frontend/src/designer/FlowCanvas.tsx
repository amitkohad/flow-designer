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
  duplicateNode,
  insertNodeOnEdge,
  nodeSubtitle,
  nodeTitle,
  withDefaultPositions,
  type DraftGraph,
} from './graphModel'
import { InsertableEdge, type InsertableFlowEdge } from './InsertableEdge'
import { InsertNodePopover } from './InsertNodePopover'
import type { InsertableNodeType } from './insertCatalog'
import { defaultSubtitle } from './nodeMeta'
import { NodeCard, type FlowCardNode } from './NodeCard'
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

function draftToFlow(
  graph: DraftGraph,
  onDuplicate: (id: string) => void,
  onDelete: (id: string) => void,
  onOpenInsert: (edgeId: string, anchor: { x: number; y: number }) => void,
): { nodes: FlowCardNode[]; edges: InsertableFlowEdge[] } {
  const positioned = withDefaultPositions(graph)
  const nodes: FlowCardNode[] = positioned.nodes.map((node) => ({
    id: node.id,
    type: 'flowCard',
    position: node.position ?? { x: 0, y: 0 },
    data: {
      title: nodeTitle(node),
      subtitle: nodeSubtitle(node, defaultSubtitle(node.type)),
      nodeType: node.type,
      onDuplicate,
      onDelete,
    },
  }))
  const edges: InsertableFlowEdge[] = positioned.edges.map((edge) => ({
    id: edge.id,
    source: edge.source,
    target: edge.target,
    type: 'insertable',
    data: {
      onOpenInsert,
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

  const handleDuplicate = useCallback(
    (id: string) => {
      onGraphChange(duplicateNode(graph, id))
    },
    [graph, onGraphChange],
  )

  const handleDelete = useCallback(
    (id: string) => {
      onGraphChange(deleteNode(graph, id))
    },
    [graph, onGraphChange],
  )

  const handleOpenInsert = useCallback(
    (edgeId: string, anchor: { x: number; y: number }) => {
      setInsertEdgeId(edgeId)
      setInsertAnchor(anchor)
    },
    [],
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

  const initial = useMemo(
    () =>
      draftToFlow(graph, handleDuplicate, handleDelete, handleOpenInsert),
    // Recreate when graph identity/content changes from parent.
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [graph],
  )

  const [nodes, setNodes, onNodesChange] = useNodesState(initial.nodes)
  const [edges, setEdges, onEdgesChange] = useEdgesState(initial.edges)

  useEffect(() => {
    const next = draftToFlow(
      graph,
      handleDuplicate,
      handleDelete,
      handleOpenInsert,
    )
    setNodes(next.nodes)
    setEdges(next.edges)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [graph])

  return (
    <div
      className="ff-flow-canvas"
      data-testid="flow-canvas"
      aria-label="Flow designer canvas"
    >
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
        onPaneClick={handleCloseInsert}
      >
        <Background
          id="dotted-grid"
          variant={BackgroundVariant.Dots}
          gap={18}
          size={1.4}
          color="#c9c4bb"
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
  )
}

export function FlowCanvas(props: FlowCanvasProps) {
  return (
    <ReactFlowProvider>
      <FlowCanvasInner {...props} />
    </ReactFlowProvider>
  )
}
