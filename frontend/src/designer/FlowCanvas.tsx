import {
  Background,
  BackgroundVariant,
  Controls,
  MiniMap,
  ReactFlow,
  ReactFlowProvider,
  useEdgesState,
  useNodesState,
  type Edge,
  type NodeTypes,
} from '@xyflow/react'
import '@xyflow/react/dist/style.css'
import { useEffect, useMemo } from 'react'
import {
  deleteNode,
  duplicateNode,
  nodeSubtitle,
  nodeTitle,
  withDefaultPositions,
  type DraftGraph,
} from './graphModel'
import { defaultSubtitle } from './nodeMeta'
import { NodeCard, type FlowCardNode } from './NodeCard'
import './FlowCanvas.css'

const nodeTypes = {
  flowCard: NodeCard,
} satisfies NodeTypes

type FlowCanvasProps = {
  graph: DraftGraph
  onGraphChange: (next: DraftGraph) => void
}

function draftToFlow(
  graph: DraftGraph,
  onDuplicate: (id: string) => void,
  onDelete: (id: string) => void,
): { nodes: FlowCardNode[]; edges: Edge[] } {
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
  const edges: Edge[] = positioned.edges.map((edge) => ({
    id: edge.id,
    source: edge.source,
    target: edge.target,
    type: 'smoothstep',
  }))
  return { nodes, edges }
}

function FlowCanvasInner({ graph, onGraphChange }: FlowCanvasProps) {
  const handleDuplicate = (id: string) => {
    onGraphChange(duplicateNode(graph, id))
  }
  const handleDelete = (id: string) => {
    onGraphChange(deleteNode(graph, id))
  }

  const initial = useMemo(
    () => draftToFlow(graph, handleDuplicate, handleDelete),
    // Recreate when graph identity/content changes from parent.
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [graph],
  )

  const [nodes, setNodes, onNodesChange] = useNodesState(initial.nodes)
  const [edges, setEdges, onEdgesChange] = useEdgesState(initial.edges)

  useEffect(() => {
    const next = draftToFlow(graph, handleDuplicate, handleDelete)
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
        fitView
        fitViewOptions={{ padding: 0.2 }}
        minZoom={0.35}
        maxZoom={1.75}
        proOptions={{ hideAttribution: true }}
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
