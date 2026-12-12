import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { type FlowDraft, getFlow, saveDraft } from '../api'
import './DesignerShell.css'

export function DesignerShell() {
  const { flowId } = useParams<{ flowId: string }>()
  const [flow, setFlow] = useState<FlowDraft | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)
  const [savedHint, setSavedHint] = useState<string | null>(null)

  useEffect(() => {
    if (!flowId) {
      return
    }
    let cancelled = false
    setError(null)
    getFlow(flowId)
      .then((data) => {
        if (!cancelled) {
          setFlow(data)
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
          <button
            type="button"
            className="btn-secondary"
            onClick={() => void onSaveDraft()}
            disabled={!flow || saving}
          >
            {saving ? 'Saving…' : 'Save draft'}
          </button>
        </div>
      </div>

      {error ? (
        <p className="designer-error" role="alert">
          {error}
        </p>
      ) : null}

      <section className="canvas-shell" aria-label="Designer canvas">
        <div className="canvas-grid">
          <p className="canvas-empty">
            Editable draft ready. Canvas nodes arrive in later stories.
          </p>
          {flow ? (
            <p className="canvas-meta">
              {flow.draft_graph.nodes?.length ?? 0} nodes ·{' '}
              {flow.draft_graph.edges?.length ?? 0} edges
            </p>
          ) : null}
        </div>
      </section>
    </main>
  )
}
