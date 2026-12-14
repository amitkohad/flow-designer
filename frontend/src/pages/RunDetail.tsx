import { useEffect, useState } from 'react'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import { type RunDetail as RunDetailModel, getRun } from '../api'
import './RunDetail.css'

function formatWhen(iso: string | null): string {
  if (!iso) {
    return '—'
  }
  const then = new Date(iso).getTime()
  if (Number.isNaN(then)) {
    return '—'
  }
  return new Date(iso).toLocaleString()
}

export function RunDetailPage() {
  const { workflowId = '' } = useParams()
  const [params] = useSearchParams()
  const runId = params.get('run_id') ?? undefined
  const [detail, setDetail] = useState<RunDetailModel | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let cancelled = false
    setLoading(true)
    setError(null)
    getRun(decodeURIComponent(workflowId), runId)
      .then((data) => {
        if (!cancelled) {
          setDetail(data)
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

  return (
    <main className="run-detail">
      <p className="run-detail-back">
        <Link to="/runs">← Runs</Link>
      </p>
      <div className="run-detail-header">
        <h1>{decodeURIComponent(workflowId)}</h1>
        <p className="run-detail-lede">
          Authoritative state from Temporal Describe (not Visibility).
        </p>
      </div>

      {detail ? (
        <p className="run-detail-note" role="note">
          {detail.consistency_note}
        </p>
      ) : (
        <p className="run-detail-note" role="note">
          Opening a run uses DescribeWorkflowExecution for authoritative status.
          The list view remains eventually consistent via Visibility.
        </p>
      )}

      {error ? (
        <p className="run-detail-error" role="alert">
          {error}
        </p>
      ) : null}

      {loading ? <p className="run-detail-empty">Loading authoritative state…</p> : null}

      {!loading && detail ? (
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
            <dt>Source</dt>
            <dd>{detail.source}</dd>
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
      ) : null}
    </main>
  )
}
