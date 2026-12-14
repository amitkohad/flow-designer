/** Draft graph helpers aligned with B2 IR draft shape (nodes + edges). */

import {
  catalogItemFor,
  type InsertableNodeType,
} from './insertCatalog'
import { DEFAULT_JOIN_POLICY, normalizeJoinPolicy, type JoinPolicy } from './joinPolicy'
import { SPLIT_PATH_LABELS } from './pathLabels'

export type { JoinPolicy }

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
  /** BranchEdge path pill label (e.g. PATH A) when leaving a Split. */
  pathLabel?: string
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

/** Merge card subtitle from inbound branch count (Figma US4). */
export function mergeBranchesSubtitle(inboundCount: number): string {
  return `Merges ${inboundCount} branches together`
}

export function inboundMergeCount(graph: DraftGraph, mergeId: string): number {
  return graph.edges.filter((e) => e.target === mergeId).length
}

/** Read JoinPolicy from a Merge node's data/config. */
export function getMergeJoinPolicy(node: DraftNode): JoinPolicy {
  const data = node.data ?? node.config ?? {}
  return normalizeJoinPolicy(data.join_policy ?? data.joinPolicy)
}

/** Persist JoinPolicy onto a Merge node (immutable graph update). */
export function updateMergeJoinPolicy(
  graph: DraftGraph,
  mergeId: string,
  policy: JoinPolicy,
): DraftGraph {
  const merge = graph.nodes.find((n) => n.id === mergeId && n.type === 'Merge')
  if (!merge) return graph
  return {
    ...graph,
    nodes: graph.nodes.map((node) => {
      if (node.id !== mergeId) return node
      return {
        ...node,
        data: {
          ...(node.data ?? {}),
          join_policy: normalizeJoinPolicy(policy),
        },
      }
    }),
  }
}

/** Patch HTTP / Notify designer fields onto a node (immutable). */
export function updateNodeDataFields(
  graph: DraftGraph,
  nodeId: string,
  fields: Record<string, unknown>,
): DraftGraph {
  if (!graph.nodes.some((n) => n.id === nodeId)) return graph
  return {
    ...graph,
    nodes: graph.nodes.map((node) => {
      if (node.id !== nodeId) return node
      return {
        ...node,
        data: {
          ...(node.data ?? {}),
          ...fields,
        },
      }
    }),
  }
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

/** Display subtitle; Merge always reflects current inbound edges. */
export function displayNodeSubtitle(
  graph: DraftGraph,
  node: DraftNode,
  fallback: string,
): string {
  if (node.type === 'Merge') {
    return mergeBranchesSubtitle(inboundMergeCount(graph, node.id))
  }
  return nodeSubtitle(node, fallback)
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
/** Horizontal spacing between Split PATH A/B/C branch cards. */
const SPLIT_BRANCH_GAP_X = 220
/** Vertical room for Split → path pills → branch row before target. */
const SPLIT_FANOUT_GAP = 260

/**
 * Splice a catalog node onto an edge: source → new → target.
 * Split inserts fan out into PATH A/B/C branches laid out horizontally.
 * Missing edge / unknown type → graph unchanged (key failure mode).
 * Downstream nodes (at/after the original target Y) shift so cards do not overlap.
 */
export function insertNodeOnEdge(
  graph: DraftGraph,
  edgeId: string,
  nodeType: InsertableNodeType,
): DraftGraph {
  const edge = graph.edges.find((e) => e.id === edgeId)
  const catalog = catalogItemFor(nodeType)
  if (!edge || !catalog) return graph

  if (nodeType === 'Split') {
    return insertSplitFanOut(graph, edge, catalog.defaultLabel, catalog.defaultSubtitle)
  }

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
  const isMerge = catalog.type === 'Merge'
  const newNode: DraftNode = {
    id: newNodeId,
    type: catalog.type,
    position: { x: midX, y: midY },
    data: {
      label: catalog.defaultLabel,
      // Linear splice creates one inbound; Merge subtitle tracks branch count.
      subtitle: isMerge
        ? mergeBranchesSubtitle(1)
        : catalog.defaultSubtitle,
      ...(catalog.defaultData ?? {}),
      ...(isMerge ? { join_policy: { ...DEFAULT_JOIN_POLICY } } : {}),
    },
  }

  const upstream: DraftEdge = {
    id: newId('e'),
    source: edge.source,
    target: newNodeId,
    pathLabel: edge.pathLabel,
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

/**
 * Insert Split with three horizontal PATH A/B/C branches that rejoin the
 * original edge target (Merge select-mode lands in C4).
 */
function insertSplitFanOut(
  graph: DraftGraph,
  edge: DraftEdge,
  splitLabel: string,
  splitSubtitle: string,
): DraftGraph {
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
        y: y + SPLIT_FANOUT_GAP,
      },
    }
  })

  const newTargetY = targetY + SPLIT_FANOUT_GAP
  const midX = (sourceX + targetX) / 2
  const splitY = sourceY + (newTargetY - sourceY) * 0.28
  const branchY = sourceY + (newTargetY - sourceY) * 0.62
  const offsets = [-SPLIT_BRANCH_GAP_X, 0, SPLIT_BRANCH_GAP_X]

  const splitId = newId('n')
  const splitNode: DraftNode = {
    id: splitId,
    type: 'Split',
    position: { x: midX, y: splitY },
    data: {
      label: splitLabel,
      subtitle: splitSubtitle,
      paths: [...SPLIT_PATH_LABELS],
    },
  }

  const branchNodes: DraftNode[] = SPLIT_PATH_LABELS.map((pathLabel, index) => {
    const letter = pathLabel.replace('PATH ', '')
    return {
      id: newId('n'),
      type: 'HTTP',
      position: { x: midX + offsets[index]!, y: branchY },
      data: {
        label: `Path ${letter}`,
        subtitle: `Parallel branch ${letter}`,
        method: 'GET',
        url: '',
        path: pathLabel,
      },
    }
  })

  const upstream: DraftEdge = {
    id: newId('e'),
    source: edge.source,
    target: splitId,
    pathLabel: edge.pathLabel,
  }

  const pathEdges: DraftEdge[] = branchNodes.map((branch, index) => ({
    id: newId('e'),
    source: splitId,
    target: branch.id,
    pathLabel: SPLIT_PATH_LABELS[index],
  }))

  const rejoinEdges: DraftEdge[] = branchNodes.map((branch) => ({
    id: newId('e'),
    source: branch.id,
    target: edge.target,
  }))

  return {
    ...graph,
    nodes: [...shiftedNodes, splitNode, ...branchNodes],
    edges: [
      ...graph.edges.filter((e) => e.id !== edge.id),
      upstream,
      ...pathEdges,
      ...rejoinEdges,
    ],
  }
}

/** Types that cannot be routed into a Merge via SELECT NODES. */
const MERGE_ROUTE_INELIGIBLE_TYPES = new Set([
  'Merge',
  'End',
  'Manual',
  'Split',
])

function canReach(
  graph: DraftGraph,
  fromId: string,
  toId: string,
): boolean {
  const seen = new Set<string>()
  const stack = [fromId]
  while (stack.length > 0) {
    const current = stack.pop()!
    if (current === toId) return true
    if (seen.has(current)) continue
    seen.add(current)
    for (const edge of graph.edges) {
      if (edge.source === current) stack.push(edge.target)
    }
  }
  return false
}

export type MergeSelectEligibility = 'eligible' | 'already_routed' | 'ineligible'

/** Classify a node for Merge SELECT NODES mode. */
export function mergeSelectEligibility(
  graph: DraftGraph,
  mergeId: string,
  nodeId: string,
): MergeSelectEligibility {
  if (nodeId === mergeId) return 'ineligible'
  const node = graph.nodes.find((n) => n.id === nodeId)
  if (!node) return 'ineligible'
  if (MERGE_ROUTE_INELIGIBLE_TYPES.has(node.type)) return 'ineligible'
  if (graph.edges.some((e) => e.source === nodeId && e.target === mergeId)) {
    return 'already_routed'
  }
  // Avoid cycles: Merge must not already reach the candidate.
  if (canReach(graph, mergeId, nodeId)) return 'ineligible'
  return 'eligible'
}

function withUpdatedMergeSubtitle(
  graph: DraftGraph,
  mergeId: string,
): DraftGraph {
  const count = inboundMergeCount(graph, mergeId)
  const subtitle = mergeBranchesSubtitle(count)
  return {
    ...graph,
    nodes: graph.nodes.map((node) => {
      if (node.id !== mergeId) return node
      const data = { ...(node.data ?? {}), subtitle }
      return { ...node, data }
    }),
  }
}

/**
 * Route a branch node into Merge: pink inbound edge, orphan End cleanup,
 * Merge subtitle update. Missing / ineligible targets leave the graph unchanged.
 */
export function routeNodeToMerge(
  graph: DraftGraph,
  mergeId: string,
  sourceId: string,
): DraftGraph {
  const merge = graph.nodes.find((n) => n.id === mergeId && n.type === 'Merge')
  if (!merge) return graph
  if (mergeSelectEligibility(graph, mergeId, sourceId) !== 'eligible') {
    return graph
  }

  const outgoing = graph.edges.filter((e) => e.source === sourceId)
  const removedEndIds = new Set<string>()
  for (const edge of outgoing) {
    const target = graph.nodes.find((n) => n.id === edge.target)
    if (target?.type === 'End') {
      removedEndIds.add(target.id)
    }
  }

  // Drop non-Merge outs from the selected node (reroute into Merge).
  let edges = graph.edges.filter(
    (e) => !(e.source === sourceId && e.target !== mergeId),
  )
  edges = [
    ...edges,
    { id: newId('e'), source: sourceId, target: mergeId },
  ]

  // Orphan End cleanup: remove Ends that lost their last inbound.
  const orphanEnds = [...removedEndIds].filter((endId) => {
    return !edges.some((e) => e.target === endId)
  })
  const orphanSet = new Set(orphanEnds)
  const nodes = graph.nodes.filter((n) => !orphanSet.has(n.id))
  edges = edges.filter(
    (e) => !orphanSet.has(e.source) && !orphanSet.has(e.target),
  )

  return withUpdatedMergeSubtitle({ ...graph, nodes, edges }, mergeId)
}
