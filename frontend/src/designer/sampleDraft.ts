import { insertNodeOnEdge, type DraftGraph } from './graphModel'

/** Linear Manual → HTTP → Wait → End draft for Designer chrome demos / offline. */
export function sampleLinearDraft(name = 'Vendor onboarding'): DraftGraph {
  return {
    meta: {
      schema: 'flowforge.graph.v0',
      name,
      status: 'Draft',
    },
    nodes: [
      {
        id: 'n-manual',
        type: 'Manual',
        position: { x: 280, y: 40 },
        data: {
          label: 'Manual start',
          subtitle: 'Trigger from UI or API',
        },
      },
      {
        id: 'n-http',
        type: 'HTTP',
        position: { x: 280, y: 160 },
        data: {
          label: 'Lookup vendor',
          subtitle: 'Execute HTTP Activity',
          method: 'GET',
          url: 'https://example.test/vendors',
        },
      },
      {
        id: 'n-wait',
        type: 'Wait',
        position: { x: 280, y: 280 },
        data: {
          label: 'Cool-off',
          subtitle: 'Delay with Workflow timer',
          duration_seconds: 5,
        },
      },
      {
        id: 'n-end',
        type: 'End',
        position: { x: 280, y: 400 },
        data: {
          label: 'Workflow End',
          subtitle: 'Terminal step',
        },
      },
    ],
    edges: [
      { id: 'e1', source: 'n-manual', target: 'n-http' },
      { id: 'e2', source: 'n-http', target: 'n-wait' },
      { id: 'e3', source: 'n-wait', target: 'n-end' },
    ],
  }
}

/** Offline C3 demo: linear draft with Split + PATH A/B/C fan-out inserted. */
export function sampleSplitDraft(name = 'Vendor onboarding'): DraftGraph {
  return insertNodeOnEdge(sampleLinearDraft(name), 'e2', 'Split')
}
