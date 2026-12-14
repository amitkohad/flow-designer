import { useEffect, useState } from 'react'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import {
  type HistoryEventSlice,
  type RunDetail as RunDetailModel,
  type TimelineStep,
  cancelRun,
  getRun,
  terminateRun,
} from '../api'
import './RunDetail.css'

function formatWhen(iso: string | null | undefined): string {
  if (!iso) {
    return '—'
  }
  const then = new Date(iso).getTime()
  if (Number.isNaN(then)) {
    return '—'
  }
  return new Date(iso).toLocaleString()
}

function shortEventType(eventType: string): string {
  return eventType.replace(/^EVENT_TYPE_/, '')
}

export function RunDetailPage() {
  const { workflowId = '' } = useParams()
  const [params] = useSearchParams()
  const runId = params.get('run_id') ?? undefined
  const [detail, setDetail] = useState<RunDetailModel | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [selectedStep, setSelectedStep] = useState<TimelineStep | null>(null)
  const [busyAction, setBusyAction] = useState<'cancel' | 'terminate' | null>(null)
  const [actionMessage, setActionMessage] = useState<string | null>(null)

  async function reload() {
    setLoading(true)
    setError(null)
    try {
      const data = await getRun(decodeURIComponent(workflowId), runId)
      setDetail(data)
      setSelectedStep((prev) => {
        if (!prev) {
          const failed = data.timeline.find((s) => s.error || s.status === 'failed')
          return failed ?? data.timeline[0] ?? null
        }
        return data.timeline.find((s) => s.id === prev.id) ?? prev
      })
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Failed to load run')
      setDetail(null)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    let cancelled = false
    setLoading(true)
    setError(null)
    getRun(decodeURIComponent(workflowId), runId)
      .then((data) => {
        if (!cancelled) {
          setDetail(data)
          const failed = data.timeline.find((s) => s.error || s.status === 'failed')
          setSelectedStep(failed ?? data.timeline[0] ?? null)
        }
      })
      .catch((err: unknown) => {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : 'Failed to load run')
          setDetail(null)
        }
      })
      .finally(() => {
        if (!cancelled) {
          setLoading(false)
        }
      })
    return () => {
      cancelled = true
    }
  }, [workflowId, runId])

  async function onCancel() {
    if (!detail?.can_cancel) return
    const ok = window.confirm(
      `Cancel run ${detail.workflow_id}? The workflow will receive a cancellation request.`,
    )
    if (!ok) return
    setBusyAction('cancel')
    setActionMessage(null)
    try {
      const result = await cancelRun(detail.workflow_id, {
        runId: detail.run_id,
        reason: 'Canceled from Flowforge Runs UI',
      })
      setActionMessage(`Cancel accepted (${result.actor}).`)
      await reload()
    } catch (err: unknown) {
      setActionMessage(err instanceof Error ? err.message : 'Cancel failed')
    } finally {
      setBusyAction(null)
    }
  }

  async function onTerminate() {
    if (!detail?.can_terminate) return
    const ok = window.confirm(
      `Terminate run ${detail.workflow_id}? This forcefully ends the execution and cannot be undone.`,
    )
    if (!ok) return
    setBusyAction('terminate')
    setActionMessage(null)
    try {
      const result = await terminateRun(detail.workflow_id, {
        runId: detail.run_id,
        reason: 'Terminated from Flowforge Runs UI',
      })
      setActionMessage(`Terminate accepted (${result.actor}).`)
      await reload()
    } catch (err: unknown) {
      setActionMessage(err instanceof Error ? err.message : 'Terminate failed')
    } finally {
      setBusyAction(null)
    }
  }

  return (
    <main className="run-detail">
      <p className="run-detail-back">
        <Link to="/runs">← Runs</Link>
      </p>
      <div className="run-detail-header">
        <div>
          <h1>{decodeURIComponent(workflowId)}</h1>
          <p className="run-detail-lede">
            Authoritative Describe + history timeline (not Visibility).
          </p>
        </div>
        {detail && (detail.can_cancel || detail.can_terminate) ? (
          <div className="run-detail-actions">
            <button
              type="button"
              className="btn-ghost"
              disabled={!detail.can_cancel || busyAction !== null}
              onClick={onCancel}
            >
              {busyAction === 'cancel' ? 'Canceling…' : 'Cancel'}
            </button>
            <button
              type="button"
              className="btn-danger"
              disabled={!detail.can_terminate || busyAction !== null}
              onClick={onTerminate}
            >
              {busyAction === 'terminate' ? 'Terminating…' : 'Terminate'}
            </button>
          </div>
        ) : null}
      </div>

      {detail ? (
        <p className="run-detail-note" role="note">
          {detail.consistency_note}
        </p>
      ) : (
        <p className="run-detail-note" role="note">
          Opening a run uses DescribeWorkflowExecution for authoritative status and
          Event History for the step debugger.
        </p>
      )}

      {actionMessage ? (
        <p className="run-detail-action-msg" role="status">
          {actionMessage}
        </p>
      ) : null}

      {error ? (
        <p className="run-detail-error" role="alert">
          {error}
        </p>
      ) : null}

      {loading ? <p className="run-detail-empty">Loading authoritative state…</p> : null}

      {!loading && detail ? (
        <>
          <dl className="run-detail-grid">
            <div>
              <dt>Status</dt>
              <dd>{detail.status ?? '—'}</dd>
            </div>
            <div>
              <dt>Run id</dt>
              <dd className="mono">{detail.run_id}</dd>
            </div>
            <div>
              <dt>Workflow type</dt>
              <dd>{detail.workflow_type}</dd>
            </div>
            <div>
              <dt>Task queue</dt>
              <dd>{detail.task_queue}</dd>
            </div>
            <div>
              <dt>Started</dt>
              <dd>{formatWhen(detail.start_time)}</dd>
            </div>
            <div>
              <dt>Closed</dt>
              <dd>{formatWhen(detail.close_time)}</dd>
            </div>
            <div>
              <dt>History length</dt>
              <dd>{detail.history_length}</dd>
            </div>
            <div>
              <dt>Timeline source</dt>
              <dd>{detail.timeline_source ?? '—'}</dd>
            </div>
            <div className="run-detail-sa">
              <dt>Search Attributes</dt>
              <dd>
                <ul>
                  {Object.entries(detail.search_attributes).length === 0 ? (
                    <li>None indexed</li>
                  ) : (
                    Object.entries(detail.search_attributes).map(([key, value]) => (
                      <li key={key}>
                        <span className="sa-key">{key}</span>
                        <span className="mono">{value}</span>
                      </li>
                    ))
                  )}
                </ul>
                <p className="run-detail-sa-hint">
                  Only opaque identifiers — zero secrets or PII in Visibility.
                </p>
              </dd>
            </div>
          </dl>

          <section className="run-timeline" aria-label="Step timeline">
            <div className="run-timeline-head">
              <h2>Step timeline</h2>
              <p>
                Parallel Activities share a group badge; Merge appears after branch work.
                Select a failed step to inspect error context.
              </p>
            </div>
            {detail.timeline.length === 0 ? (
              <p className="run-detail-empty">No timeline steps yet.</p>
            ) : (
              <ol className="run-timeline-list">
                {detail.timeline.map((step) => (
                  <li key={`${step.id}:${step.kind}:${step.title}`}>
                    <button
                      type="button"
                      className={
                        selectedStep?.id === step.id
                          ? 'timeline-row timeline-row-selected'
                          : 'timeline-row'
                      }
                      onClick={() => setSelectedStep(step)}
                    >
                      <span className={`timeline-kind kind-${step.kind.toLowerCase()}`}>
                        {step.kind}
                      </span>
                      <span className="timeline-main">
                        <span className="timeline-title">{step.title}</span>
                        <span className="timeline-meta">
                          {step.parallel_group ? (
                            <span className="parallel-pill">{step.parallel_group}</span>
                          ) : null}
                          {formatWhen(step.started_at)}
                        </span>
                      </span>
                      <span
                        className={`timeline-status status-${step.status.toLowerCase()}`}
                      >
                        {step.status}
                      </span>
                    </button>
                  </li>
                ))}
              </ol>
            )}

            {selectedStep ? (
              <div className="timeline-inspect" role="region" aria-label="Step detail">
                <h3>{selectedStep.title}</h3>
                <p className="timeline-inspect-status">Status: {selectedStep.status}</p>
                {selectedStep.error ? (
                  <pre className="timeline-error" data-testid="step-error">
                    {selectedStep.error}
                  </pre>
                ) : (
                  <p className="run-detail-empty">No error on this step.</p>
                )}
                {Object.keys(selectedStep.detail).length > 0 ? (
                  <pre className="timeline-detail">
                    {JSON.stringify(selectedStep.detail, null, 2)}
                  </pre>
                ) : null}
              </div>
            ) : null}
          </section>

          <section className="run-history" aria-label="Event history slice">
            <h2>Event history</h2>
            <p className="run-history-lede">
              Compact history slice for debugger context (not a full Temporal UI
              replacement).
            </p>
            <ul className="run-history-list">
              {detail.history_events.map((ev: HistoryEventSlice) => (
                <li key={ev.event_id}>
                  <span className="mono">{ev.event_id}</span>
                  <span>{shortEventType(ev.event_type)}</span>
                  <span className="run-meta">{formatWhen(ev.event_time)}</span>
                  {ev.summary?.message ? (
                    <span className="history-fail">{String(ev.summary.message)}</span>
                  ) : null}
                </li>
              ))}
            </ul>
          </section>
        </>
      ) : null}
    </main>
  )
}
