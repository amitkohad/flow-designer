import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import {
  type FlowDraft,
  type WebhookTrigger,
  configureWebhook,
  getFlow,
  getWebhookTrigger,
  runNow,
  saveDraft,
} from '../api'
import './DesignerShell.css'

const API_BASE = import.meta.env.VITE_API_BASE ?? 'http://127.0.0.1:8000'

export function DesignerShell() {
  const { flowId } = useParams<{ flowId: string }>()
  const [flow, setFlow] = useState<FlowDraft | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)
  const [savedHint, setSavedHint] = useState<string | null>(null)
  const [running, setRunning] = useState(false)
  const [runHint, setRunHint] = useState<string | null>(null)
  const [inputsText, setInputsText] = useState('{\n  \n}')
  const [webhook, setWebhook] = useState<WebhookTrigger | null>(null)
  const [webhookBusy, setWebhookBusy] = useState(false)

  useEffect(() => {
    if (!flowId) {
      return
    }
    let cancelled = false
    setError(null)
    Promise.all([getFlow(flowId), getWebhookTrigger(flowId)])
      .then(([data, hook]) => {
        if (!cancelled) {
          setFlow(data)
          setWebhook(hook)
        }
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
    if (!flow || !flowId) {
      return
    }
    setSaving(true)
    setError(null)
    try {
      const nextGraph = {
        nodes: flow.draft_graph.nodes ?? [],
        edges: flow.draft_graph.edges ?? [],
        meta: {
          ...(flow.draft_graph.meta ?? {}),
          schema: 'flowforge.graph.v0',
          touched_at: new Date().toISOString(),
        },
      }
      const updated = await saveDraft(flowId, nextGraph)
      setFlow(updated)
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
      setRunHint(
        `Started v${result.flow_version} · ${result.workflow_id}`,
      )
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

  const published = flow?.latest_version != null

  return (
    <main className="designer-shell">
      <div className="designer-toolbar">
        <Link to="/flows" className="back-link">
          ← Flows
        </Link>
        <h1 className="designer-title">
          {flow ? flow.name : 'Loading draft…'}
        </h1>
        <div className="designer-actions">
          {savedHint ? <span className="save-hint">{savedHint}</span> : null}
          {runHint ? <span className="run-hint">{runHint}</span> : null}
          <button
            type="button"
            className="btn-secondary"
            onClick={() => void onSaveDraft()}
            disabled={!flow || saving}
          >
            {saving ? 'Saving…' : 'Save draft'}
          </button>
          <button
            type="button"
            className="btn-run-now"
            onClick={() => void onRunNow()}
            disabled={!flow || !published || running}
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
        <div className="canvas-grid">
          <p className="canvas-empty">
            Editable draft ready. Canvas nodes arrive in later stories.
          </p>
          {flow ? (
            <p className="canvas-meta">
              {flow.draft_graph.nodes?.length ?? 0} nodes ·{' '}
              {flow.draft_graph.edges?.length ?? 0} edges
              {published ? ` · Published v${flow.latest_version}` : ' · Draft'}
            </p>
          ) : null}
        </div>
      </section>
    </main>
  )
}
