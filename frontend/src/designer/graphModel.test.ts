import { describe, expect, it } from 'vitest'
import { deleteNode, duplicateNode, nodeTitle, type DraftGraph } from './graphModel'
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
