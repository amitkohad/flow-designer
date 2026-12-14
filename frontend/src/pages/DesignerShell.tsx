import { useEffect, useMemo, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import {
  type FlowDraft,
  type FlowVersionHistoryItem,
  type WebhookTrigger,
  configureWebhook,
  getFlow,
  getWebhookTrigger,
  listFlowVersions,
  publishFlow,
  runNow,
  saveDraft,
} from '../api'
import { FlowCanvas } from '../designer/FlowCanvas'
import {
  withDefaultPositions,
  type DraftEdge,
  type DraftGraph,
  type DraftNode,
} from '../designer/graphModel'
import {
  sampleJoinPolicyDraft,
  sampleLinearDraft,
  sampleMergeSelectDraft,
  sampleSplitDraft,
} from '../designer/sampleDraft'
import './DesignerShell.css'

const API_BASE = import.meta.env.VITE_API_BASE ?? 'http://127.0.0.1:8000'

function asDraftGraph(raw: FlowDraft['draft_graph'] | undefined): DraftGraph {
  const nodes = Array.isArray(raw?.nodes) ? (raw.nodes as DraftNode[]) : []
  const edges = Array.isArray(raw?.edges) ? (raw.edges as DraftEdge[]) : []
  return {
    nodes,
    edges,
    meta: raw?.meta,
  }
}

export function DesignerShell() {
  const { flowId } = useParams<{ flowId: string }>()
  const [flow, setFlow] = useState<FlowDraft | null>(null)
  const [graph, setGraph] = useState<DraftGraph | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)
  const [savedHint, setSavedHint] = useState<string | null>(null)
  const [running, setRunning] = useState(false)
  const [runHint, setRunHint] = useState<string | null>(null)
  const [inputsText, setInputsText] = useState('{\n  \n}')
  const [webhook, setWebhook] = useState<WebhookTrigger | null>(null)
  const [webhookBusy, setWebhookBusy] = useState(false)
  const [historyOpen, setHistoryOpen] = useState(false)
  const [history, setHistory] = useState<FlowVersionHistoryItem[] | null>(null)
  const [historyError, setHistoryError] = useState<string | null>(null)
  const [publishing, setPublishing] = useState(false)

  useEffect(() => {
    if (!flowId) {
      return
    }
    let cancelled = false
    setError(null)
    setGraph(null)

    // Offline chrome demos — no BFF required (C1/C3/C4 walkthrough / local UX check).
    if (
      flowId === 'demo' ||
      flowId === 'demo-split' ||
      flowId === 'demo-merge' ||
      flowId === 'demo-join'
    ) {
      const demo =
        flowId === 'demo-join'
          ? sampleJoinPolicyDraft('Vendor onboarding')
          : flowId === 'demo-merge'
            ? sampleMergeSelectDraft('Vendor onboarding')
            : flowId === 'demo-split'
              ? sampleSplitDraft('Vendor onboarding')
              : sampleLinearDraft('Vendor onboarding')
      setFlow({
        id: '00000000-0000-4000-8000-000000000001',
        tenant_id: 'acme',
        name: 'Vendor onboarding',
        description:
          flowId === 'demo-join'
            ? 'Offline Merge join policy inspector demo'
            : flowId === 'demo-merge'
              ? 'Offline Merge SELECT NODES demo'
              : flowId === 'demo-split'
                ? 'Offline Split PATH A/B/C demo'
                : 'Offline designer chrome demo',
        draft_graph: {
          nodes: demo.nodes,
          edges: demo.edges,
          meta: demo.meta,
        },
        latest_version: null,
      })
      setGraph(withDefaultPositions(demo))
      setWebhook(null)
      return () => {
        cancelled = true
      }
    }

    Promise.all([getFlow(flowId), getWebhookTrigger(flowId)])
      .then(([data, hook]) => {
        if (cancelled) {
          return
        }
        setFlow(data)
        setWebhook(hook)
        const parsed = asDraftGraph(data.draft_graph)
        setGraph(
          withDefaultPositions(
            parsed.nodes.length > 0 ? parsed : sampleLinearDraft(data.name),
          ),
        )
      })
      .catch((err: unknown) => {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : 'Failed to load draft')
        }
      })
    return () => {
      cancelled = true
    }
  }, [flowId])

  async function onSaveDraft() {
    if (!flow || !flowId || !graph) {
      return
    }
    setSaving(true)
    setError(null)
    try {
      const nextGraph = {
        nodes: graph.nodes,
        edges: graph.edges,
        meta: {
          ...(graph.meta ?? {}),
          schema: 'flowforge.graph.v0',
          touched_at: new Date().toISOString(),
        },
      }
      const updated = await saveDraft(flowId, nextGraph)
      setFlow(updated)
      setGraph(withDefaultPositions(asDraftGraph(updated.draft_graph)))
      setSavedHint('Draft saved')
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Save failed')
    } finally {
      setSaving(false)
    }
  }

  async function onRunNow() {
    if (!flowId) {
      return
    }
    setRunning(true)
    setError(null)
    setRunHint(null)
    try {
      let inputs: Record<string, unknown> = {}
      const trimmed = inputsText.trim()
      if (trimmed && trimmed !== '{' && trimmed !== '{\n}') {
        inputs = JSON.parse(trimmed) as Record<string, unknown>
      }
      const result = await runNow(flowId, inputs)
      setRunHint(`Started v${result.flow_version} · ${result.workflow_id}`)
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Run now failed')
    } finally {
      setRunning(false)
    }
  }

  async function onConfigureWebhook() {
    if (!flowId) {
      return
    }
    setWebhookBusy(true)
    setError(null)
    try {
      const next = await configureWebhook(flowId, {})
      setWebhook(next)
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Webhook configure failed')
    } finally {
      setWebhookBusy(false)
    }
  }

  async function onPublish() {
    if (!flowId || flowId.startsWith('demo')) {
      return
    }
    setPublishing(true)
    setError(null)
    try {
      const next = await publishFlow(
        flowId,
        `Published from Designer · ${new Date().toISOString()}`,
      )
      setFlow((prev) =>
        prev ? { ...prev, latest_version: next.version } : prev,
      )
      if (historyOpen) {
        const rows = await listFlowVersions(flowId)
        setHistory(rows)
      }
      setSavedHint(`Published v${next.version}`)
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Publish failed')
    } finally {
      setPublishing(false)
    }
  }

  async function onToggleHistory() {
    if (!flowId || flowId.startsWith('demo')) {
      setHistoryOpen((open) => !open)
      setHistory([])
      return
    }
    const nextOpen = !historyOpen
    setHistoryOpen(nextOpen)
    if (!nextOpen) {
      return
    }
    setHistoryError(null)
    try {
      const rows = await listFlowVersions(flowId)
      setHistory(rows)
    } catch (err: unknown) {
      setHistory([])
      setHistoryError(
        err instanceof Error ? err.message : 'Failed to load version history',
      )
    }
  }

  const published = flow?.latest_version != null
  const nodeCount = useMemo(() => graph?.nodes.length ?? 0, [graph])
  const edgeCount = useMemo(() => graph?.edges.length ?? 0, [graph])
  const isDemo = Boolean(flowId?.startsWith('demo'))

  return (
    <main className="designer-shell" data-testid="designer-shell">
      <div className="designer-toolbar">
        <Link to="/flows" className="back-link">
          ← Flows
        </Link>
        <h1 className="designer-title">
          {flow ? flow.name : 'Loading draft…'}
        </h1>
        <span className="designer-status">Draft</span>
        <span className="designer-mode">Build mode · dotted grid</span>
        <div className="designer-actions">
          {savedHint ? <span className="save-hint">{savedHint}</span> : null}
          {runHint ? <span className="run-hint">{runHint}</span> : null}
          <button
            type="button"
            className="btn-secondary"
            onClick={() => void onSaveDraft()}
            disabled={!flow || !graph || saving || isDemo}
          >
            {saving ? 'Saving…' : 'Save draft'}
          </button>
          <button
            type="button"
            className="btn-secondary"
            onClick={() => void onPublish()}
            disabled={!flow || !graph || publishing || isDemo}
            title="Create immutable flow_version (publisher role)"
          >
            {publishing ? 'Publishing…' : 'Publish'}
          </button>
          <button
            type="button"
            className="btn-secondary"
            onClick={() => void onToggleHistory()}
            disabled={!flow}
            aria-expanded={historyOpen}
          >
            {historyOpen ? 'Hide history' : 'Version history'}
          </button>
          <button
            type="button"
            className="btn-run-now"
            onClick={() => void onRunNow()}
            disabled={!flow || !published || running || isDemo}
            title={
              published
                ? `Start published v${flow?.latest_version}`
                : 'Publish before Run now'
            }
          >
            {running ? 'Starting…' : 'Run now'}
          </button>
        </div>
      </div>

      {historyOpen ? (
        <section className="version-history" aria-label="Version history">
          <h2>Version history</h2>
          <p className="version-history-lede">
            Prior immutable flow versions with changelog and publisher.
          </p>
          {historyError ? (
            <p className="designer-error" role="alert">
              {historyError}
            </p>
          ) : null}
          {history && history.length === 0 && !historyError ? (
            <p className="version-history-empty">No published versions yet.</p>
          ) : null}
          {history && history.length > 0 ? (
            <ol className="version-history-list">
              {history.map((row) => (
                <li key={row.version}>
                  <span className="vh-version">v{row.version}</span>
                  <span className="vh-meta">
                    {row.published_by ?? 'unknown'} ·{' '}
                    {new Date(row.published_at).toLocaleString()}
                  </span>
                  <span className="vh-changelog">
                    {row.changelog?.trim() || 'No changelog'}
                  </span>
                </li>
              ))}
            </ol>
          ) : null}
        </section>
      ) : null}

      {error ? (
        <p className="designer-error" role="alert">
          {error}
        </p>
      ) : null}

      <section className="triggers-panel" aria-label="Triggers">
        <div className="trigger-block">
          <h2>Run now inputs</h2>
          <p className="trigger-lede">
            {published
              ? `Manual start for published v${flow?.latest_version}.`
              : 'Publish this flow before Run now or webhook.'}
          </p>
          <label className="inputs-field">
            <span className="sr-only">Run inputs JSON</span>
            <textarea
              value={inputsText}
              onChange={(e) => setInputsText(e.target.value)}
              spellCheck={false}
              rows={4}
              disabled={!published}
            />
          </label>
        </div>
        <div className="trigger-block">
          <h2>Webhook</h2>
          <p className="trigger-lede">
            HTTP POST starts a run pinned to the configured flow version.
          </p>
          {webhook ? (
            <p className="webhook-url">
              <code>
                POST {API_BASE}
                {webhook.path}
              </code>
              <span className="webhook-meta"> · v{webhook.flow_version}</span>
            </p>
          ) : (
            <p className="webhook-empty">No webhook configured yet.</p>
          )}
          <button
            type="button"
            className="btn-secondary"
            onClick={() => void onConfigureWebhook()}
            disabled={!published || webhookBusy}
          >
            {webhookBusy
              ? 'Saving…'
              : webhook
                ? 'Refresh webhook pin'
                : 'Configure webhook'}
          </button>
        </div>
      </section>

      <section className="canvas-shell" aria-label="Designer canvas">
        <div className="canvas-host">
          {graph ? (
            <FlowCanvas graph={graph} onGraphChange={setGraph} />
          ) : (
            <p className="canvas-empty">Loading canvas…</p>
          )}
        </div>
        {flow ? (
          <p className="canvas-meta">
            {nodeCount} nodes · {edgeCount} edges
            {published ? ` · Published v${flow.latest_version}` : ' · Draft'}
          </p>
        ) : null}
      </section>
    </main>
  )
}
