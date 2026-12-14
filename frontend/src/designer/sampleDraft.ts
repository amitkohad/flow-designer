import {
  insertNodeOnEdge,
  routeNodeToMerge,
  type DraftGraph,
} from './graphModel'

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

/**
 * Offline C4 demo: Split paths with Merge SELECT NODES setup.
 * Path A (Credit) already routed; Path B (Sanctions) + Path C (Enrich)
 * still terminate at orphan Ends for select-mode routing.
 */
export function sampleMergeSelectDraft(
  name = 'Vendor onboarding',
): DraftGraph {
  return {
    meta: {
      schema: 'flowforge.graph.v0',
      name,
      status: 'Draft',
      demo: 'merge-select',
    },
    nodes: [
      {
        id: 'n-manual',
        type: 'Manual',
        position: { x: 400, y: 20 },
        data: { label: 'Manual start', subtitle: 'Trigger from UI or API' },
      },
      {
        id: 'n-lookup',
        type: 'HTTP',
        position: { x: 400, y: 120 },
        data: {
          label: 'Lookup vendor',
          subtitle: 'GET /vendors',
          method: 'GET',
          url: 'https://example.test/vendors',
        },
      },
      {
        id: 'n-split',
        type: 'Split',
        position: { x: 400, y: 230 },
        data: {
          label: 'Split',
          subtitle: 'Fan-out parallel branches',
          paths: ['PATH A', 'PATH B', 'PATH C'],
        },
      },
      {
        id: 'n-credit',
        type: 'HTTP',
        position: { x: 180, y: 360 },
        data: {
          label: 'Credit check',
          subtitle: 'Execute HTTP Activity',
          method: 'GET',
          url: '',
          path: 'PATH A',
        },
      },
      {
        id: 'n-sanctions',
        type: 'HTTP',
        position: { x: 400, y: 360 },
        data: {
          label: 'Sanctions screen',
          subtitle: 'Execute HTTP Activity',
          method: 'GET',
          url: '',
          path: 'PATH B',
        },
      },
      {
        id: 'n-enrich',
        type: 'HTTP',
        position: { x: 620, y: 360 },
        data: {
          label: 'Enrich profile',
          subtitle: 'Execute HTTP Activity',
          method: 'GET',
          url: '',
          path: 'PATH C',
        },
      },
      {
        id: 'n-end-b',
        type: 'End',
        position: { x: 400, y: 500 },
        data: { label: 'Workflow End', subtitle: 'Terminal step' },
      },
      {
        id: 'n-end-c',
        type: 'End',
        position: { x: 620, y: 500 },
        data: { label: 'Workflow End', subtitle: 'Terminal step' },
      },
      {
        id: 'n-merge',
        type: 'Merge',
        position: { x: 180, y: 520 },
        data: {
          label: 'Merge checks',
          subtitle: 'Merges 1 branches together',
          join_policy: {
            mode: 'wait_all',
            n_of_m: null,
            fail_fast: false,
            ignore_failures: false,
            per_branch_timeout_seconds: null,
            overall_timeout_seconds: null,
          },
        },
      },
      {
        id: 'n-approve',
        type: 'HumanApproval',
        position: { x: 180, y: 660 },
        data: {
          label: 'Approve vendor',
          subtitle: 'Await human decision',
          assignees: ['finance@acme.test', 'ops@acme.test'],
        },
      },
      {
        id: 'n-end',
        type: 'End',
        position: { x: 180, y: 780 },
        data: { label: 'Workflow End', subtitle: 'Terminal step' },
      },
    ],
    edges: [
      { id: 'e-m-l', source: 'n-manual', target: 'n-lookup' },
      { id: 'e-l-s', source: 'n-lookup', target: 'n-split' },
      {
        id: 'e-s-a',
        source: 'n-split',
        target: 'n-credit',
        pathLabel: 'PATH A',
      },
      {
        id: 'e-s-b',
        source: 'n-split',
        target: 'n-sanctions',
        pathLabel: 'PATH B',
      },
      {
        id: 'e-s-c',
        source: 'n-split',
        target: 'n-enrich',
        pathLabel: 'PATH C',
      },
      { id: 'e-a-merge', source: 'n-credit', target: 'n-merge' },
      { id: 'e-b-end', source: 'n-sanctions', target: 'n-end-b' },
      { id: 'e-c-end', source: 'n-enrich', target: 'n-end-c' },
      { id: 'e-merge-appr', source: 'n-merge', target: 'n-approve' },
      { id: 'e-appr-end', source: 'n-approve', target: 'n-end' },
    ],
  }
}

/**
 * Offline C5 demo: all three Split paths already routed into Merge
 * so the join-policy inspector shows M=3.
 */
export function sampleJoinPolicyDraft(name = 'Vendor onboarding'): DraftGraph {
  const base = sampleMergeSelectDraft(name)
  let graph = routeNodeToMerge(base, 'n-merge', 'n-sanctions')
  graph = routeNodeToMerge(graph, 'n-merge', 'n-enrich')
  return {
    ...graph,
    meta: {
      ...(graph.meta ?? {}),
      demo: 'join-policy',
    },
  }
}
