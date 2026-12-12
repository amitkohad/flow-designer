/** Draft graph helpers aligned with B2 IR draft shape (nodes + edges). */

import {
  catalogItemFor,
  type InsertableNodeType,
} from './insertCatalog'

export type DraftPosition = { x: number; y: number }

export type DraftNodeData = {
  label?: string
  subtitle?: string
  title?: string
  method?: string
  url?: string
  duration_seconds?: number
  [key: string]: unknown
}

export type DraftNode = {
  id: string
  type: string
  position?: DraftPosition
  data?: DraftNodeData
  config?: DraftNodeData
}

export type DraftEdge = {
  id: string
  source: string
  target: string
}

export type DraftGraph = {
  nodes: DraftNode[]
  edges: DraftEdge[]
  meta?: Record<string, unknown>
}

export function nodeTitle(node: DraftNode): string {
  const data = node.data ?? node.config ?? {}
  if (typeof data.label === 'string' && data.label.trim()) return data.label
  if (typeof data.title === 'string' && data.title.trim()) return data.title
  return node.type
}

export function nodeSubtitle(node: DraftNode, fallback: string): string {
  const data = node.data ?? node.config ?? {}
  if (typeof data.subtitle === 'string' && data.subtitle.trim()) {
    return data.subtitle
  }
  if (node.type === 'HTTP') {
    const method = typeof data.method === 'string' ? data.method : 'GET'
    const url = typeof data.url === 'string' ? data.url : ''
    if (url) return `${method} ${url}`
  }
  if (node.type === 'Wait' && data.duration_seconds != null) {
    return `Wait ${data.duration_seconds}s`
  }
  return fallback
}

function newId(prefix: string): string {
  return `${prefix}-${crypto.randomUUID().slice(0, 8)}`
}

/** Duplicate a node (offset position) and leave edges unchanged. */
export function duplicateNode(graph: DraftGraph, nodeId: string): DraftGraph {
  const source = graph.nodes.find((n) => n.id === nodeId)
  if (!source) return graph

  const copy: DraftNode = {
    ...structuredClone(source),
    id: newId('n'),
    position: {
      x: (source.position?.x ?? 0) + 36,
      y: (source.position?.y ?? 0) + 36,
    },
  }
  if (copy.data && typeof copy.data.label === 'string') {
    copy.data = { ...copy.data, label: `${copy.data.label} (copy)` }
  }

  return {
    ...graph,
    nodes: [...graph.nodes, copy],
  }
}

/** Delete a node and any edges that referenced it. */
export function deleteNode(graph: DraftGraph, nodeId: string): DraftGraph {
  return {
    ...graph,
    nodes: graph.nodes.filter((n) => n.id !== nodeId),
    edges: graph.edges.filter(
      (e) => e.source !== nodeId && e.target !== nodeId,
    ),
  }
}

export function withDefaultPositions(graph: DraftGraph): DraftGraph {
  let y = 40
  const x = 280
  const gap = 120
  return {
    ...graph,
    nodes: graph.nodes.map((node) => {
      if (node.position) return node
      const positioned = { ...node, position: { x, y } }
      y += gap
      return positioned
    }),
  }
}

const INSERT_GAP = 120

/**
 * Splice a catalog node onto an edge: source → new → target.
 * Missing edge / unknown type → graph unchanged (key failure mode).
 * Downstream nodes (at/after the original target Y) shift by INSERT_GAP
 * so the new card does not overlap neighbours on the linear demo layout.
 */
export function insertNodeOnEdge(
  graph: DraftGraph,
  edgeId: string,
  nodeType: InsertableNodeType,
): DraftGraph {
  const edge = graph.edges.find((e) => e.id === edgeId)
  const catalog = catalogItemFor(nodeType)
  if (!edge || !catalog) return graph

  const source = graph.nodes.find((n) => n.id === edge.source)
  const target = graph.nodes.find((n) => n.id === edge.target)
  const sourceX = source?.position?.x ?? 280
  const targetX = target?.position?.x ?? 280
  const sourceY = source?.position?.y ?? 0
  const targetY = target?.position?.y ?? sourceY + INSERT_GAP

  const shiftedNodes = graph.nodes.map((node) => {
    const y = node.position?.y ?? 0
    if (y < targetY) return node
    return {
      ...node,
      position: {
        x: node.position?.x ?? sourceX,
        y: y + INSERT_GAP,
      },
    }
  })

  const newTargetY = targetY + INSERT_GAP
  const midX = (sourceX + targetX) / 2
  const midY = (sourceY + newTargetY) / 2

  const newNodeId = newId('n')
  const newNode: DraftNode = {
    id: newNodeId,
    type: catalog.type,
    position: { x: midX, y: midY },
    data: {
      label: catalog.defaultLabel,
      subtitle: catalog.defaultSubtitle,
      ...(catalog.defaultData ?? {}),
    },
  }

  const upstream: DraftEdge = {
    id: newId('e'),
    source: edge.source,
    target: newNodeId,
  }
  const downstream: DraftEdge = {
    id: newId('e'),
    source: newNodeId,
    target: edge.target,
  }

  return {
    ...graph,
    nodes: [...shiftedNodes, newNode],
    edges: [
      ...graph.edges.filter((e) => e.id !== edgeId),
      upstream,
      downstream,
    ],
  }
}
