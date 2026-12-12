import { describe, expect, it } from 'vitest'
import {
  deleteNode,
  duplicateNode,
  insertNodeOnEdge,
  nodeTitle,
  type DraftGraph,
} from './graphModel'
import { sampleLinearDraft } from './sampleDraft'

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
