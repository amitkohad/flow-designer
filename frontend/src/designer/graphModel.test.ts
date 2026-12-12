import { describe, expect, it } from 'vitest'
import {
  deleteNode,
  duplicateNode,
  insertNodeOnEdge,
  mergeBranchesSubtitle,
  mergeSelectEligibility,
  nodeTitle,
  routeNodeToMerge,
  type DraftGraph,
} from './graphModel'
import { sampleLinearDraft, sampleMergeSelectDraft } from './sampleDraft'

function base(): DraftGraph {
  return sampleLinearDraft()
}

describe('graphModel (C1 Dup/Del)', () => {
  it('duplicates a node with a new id and offset position', () => {
    const graph = base()
    const next = duplicateNode(graph, 'n-http')
    expect(next.nodes).toHaveLength(graph.nodes.length + 1)
    const copy = next.nodes.find((n) => n.id !== 'n-http' && n.type === 'HTTP')
    expect(copy).toBeDefined()
    expect(copy?.id).not.toBe('n-http')
    expect(copy?.position?.x).toBe((graph.nodes[1].position?.x ?? 0) + 36)
    expect(nodeTitle(copy!)).toContain('(copy)')
    expect(next.edges).toEqual(graph.edges)
  })

  it('deletes a node and incident edges', () => {
    const graph = base()
    const next = deleteNode(graph, 'n-wait')
    expect(next.nodes.map((n) => n.id)).toEqual([
      'n-manual',
      'n-http',
      'n-end',
    ])
    expect(next.edges.every((e) => e.source !== 'n-wait' && e.target !== 'n-wait')).toBe(
      true,
    )
  })
})

describe('graphModel insertNodeOnEdge (C2 US2)', () => {
  it('splices HTTP onto an edge between source and target', () => {
    const graph = base()
    const waitY = graph.nodes.find((n) => n.id === 'n-wait')!.position!.y
    const next = insertNodeOnEdge(graph, 'e2', 'HTTP')
    expect(next.nodes).toHaveLength(graph.nodes.length + 1)
    const inserted = next.nodes.find(
      (n) => n.type === 'HTTP' && n.id !== 'n-http',
    )
    expect(inserted).toBeDefined()
    expect(nodeTitle(inserted!)).toBe('HTTP request')
    expect(next.edges.some((e) => e.id === 'e2')).toBe(false)
    expect(
      next.edges.some((e) => e.source === 'n-http' && e.target === inserted!.id),
    ).toBe(true)
    expect(
      next.edges.some((e) => e.source === inserted!.id && e.target === 'n-wait'),
    ).toBe(true)
    // Downstream nodes shift so the spliced card has room.
    expect(next.nodes.find((n) => n.id === 'n-wait')!.position!.y).toBe(
      waitY + 120,
    )
  })

  it('leaves the graph unchanged when the edge is missing', () => {
    const graph = base()
    const next = insertNodeOnEdge(graph, 'missing-edge', 'HTTP')
    expect(next).toEqual(graph)
  })
})

describe('graphModel insert Split fan-out (C3 US3)', () => {
  it('inserts Split with PATH A/B/C pills and horizontal branch layout', () => {
    const graph = base()
    const next = insertNodeOnEdge(graph, 'e2', 'Split')
    const split = next.nodes.find((n) => n.type === 'Split')
    expect(split).toBeDefined()

    const pathEdges = next.edges.filter(
      (e) => e.source === split!.id && e.pathLabel,
    )
    expect(pathEdges.map((e) => e.pathLabel).sort()).toEqual([
      'PATH A',
      'PATH B',
      'PATH C',
    ])

    const branchIds = pathEdges.map((e) => e.target)
    const branches = next.nodes.filter((n) => branchIds.includes(n.id))
    expect(branches).toHaveLength(3)

    const xs = branches.map((n) => n.position!.x).sort((a, b) => a - b)
    expect(xs[0]).toBeLessThan(xs[1]!)
    expect(xs[1]).toBeLessThan(xs[2]!)
    // Same row → horizontal fan-out.
    expect(new Set(branches.map((n) => n.position!.y)).size).toBe(1)
    expect(branches.every((n) => (n.position?.y ?? 0) > (split!.position?.y ?? 0))).toBe(
      true,
    )

    // Branches rejoin the original edge target (Merge lands in C4).
    expect(
      branches.every((b) =>
        next.edges.some((e) => e.source === b.id && e.target === 'n-wait'),
      ),
    ).toBe(true)
  })

  it('leaves the graph unchanged when Split targets a missing edge', () => {
    const graph = base()
    const next = insertNodeOnEdge(graph, 'missing-edge', 'Split')
    expect(next).toEqual(graph)
  })
})

describe('graphModel routeNodeToMerge (C4 US4)', () => {
  it('routes Sanctions to Merge with pink inbound, orphan End cleanup, subtitle', () => {
    const graph = sampleMergeSelectDraft()
    expect(mergeSelectEligibility(graph, 'n-merge', 'n-sanctions')).toBe(
      'eligible',
    )
    expect(mergeSelectEligibility(graph, 'n-merge', 'n-credit')).toBe(
      'already_routed',
    )

    const next = routeNodeToMerge(graph, 'n-merge', 'n-sanctions')
    expect(
      next.edges.some((e) => e.source === 'n-sanctions' && e.target === 'n-merge'),
    ).toBe(true)
    expect(next.nodes.some((n) => n.id === 'n-end-b')).toBe(false)
    expect(next.edges.some((e) => e.id === 'e-b-end')).toBe(false)

    const merge = next.nodes.find((n) => n.id === 'n-merge')
    expect(merge?.data?.subtitle).toBe(mergeBranchesSubtitle(2))
  })

  it('leaves the graph unchanged for ineligible or missing Merge', () => {
    const graph = sampleMergeSelectDraft()
    expect(routeNodeToMerge(graph, 'n-merge', 'n-credit')).toEqual(graph)
    expect(routeNodeToMerge(graph, 'n-merge', 'n-end-b')).toEqual(graph)
    expect(routeNodeToMerge(graph, 'missing-merge', 'n-sanctions')).toEqual(
      graph,
    )
  })
})
