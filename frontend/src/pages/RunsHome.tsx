import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  type RunListItem,
  WORKSPACE_LABEL,
  listRuns,
} from '../api'
import './RunsHome.css'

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

function statusClass(status: string | null): string {
  const key = (status ?? '').toLowerCase()
  if (key === 'completed') {
    return 'status-pill status-completed'
  }
  if (key === 'failed' || key === 'terminated' || key === 'timed_out') {
    return 'status-pill status-failed'
  }
  if (key === 'running') {
    return 'status-pill status-running'
  }
  return 'status-pill status-other'
}

export function RunsHome() {
  const [flowId, setFlowId] = useState('')
  const [status, setStatus] = useState('all')
  const [rows, setRows] = useState<RunListItem[]>([])
  const [note, setNote] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let cancelled = false
    const handle = window.setTimeout(() => {
      setLoading(true)
      setError(null)
      listRuns({
        flowId: flowId || undefined,
        status: status === 'all' ? undefined : status,
      })
        .then((data) => {
          if (!cancelled) {
            setRows(data.items)
            setNote(data.consistency_note)
          }
        })
        .catch((err: unknown) => {
          if (!cancelled) {
            setError(err instanceof Error ? err.message : 'Failed to load runs')
            setRows([])
            setNote(null)
          }
        })
        .finally(() => {
          if (!cancelled) {
            setLoading(false)
          }
        })
    }, flowId ? 180 : 0)

    return () => {
      cancelled = true
      window.clearTimeout(handle)
    }
  }, [flowId, status])

  return (
    <main className="runs-home">
      <div className="runs-header">
        <div>
          <h1>Runs</h1>
          <p className="runs-lede">
            Visibility browser for {WORKSPACE_LABEL} · Prod
          </p>
        </div>
      </div>

      <p className="runs-consistency" role="note">
        {note ??
          'Run lists come from Temporal Visibility and are eventually consistent — they may lag briefly after a start or status change. Open a run for authoritative Describe state. Search Attributes store only TenantId, FlowId, and FlowVersion — never secrets or PII.'}
      </p>

      <div className="runs-filters">
        <label className="search-field">
          <span className="sr-only">Filter by FlowId</span>
          <input
            type="search"
            placeholder="Filter by FlowId…"
            value={flowId}
            onChange={(e) => setFlowId(e.target.value)}
            autoComplete="off"
            aria-label="Filter by FlowId"
          />
        </label>
        <label className="filter-select">
          <span className="sr-only">Status</span>
          <select
            value={status}
            onChange={(e) => setStatus(e.target.value)}
            aria-label="Status filter"
          >
            <option value="all">Status: All</option>
            <option value="running">Status: Running</option>
            <option value="completed">Status: Completed</option>
            <option value="failed">Status: Failed</option>
            <option value="canceled">Status: Canceled</option>
            <option value="terminated">Status: Terminated</option>
          </select>
        </label>
      </div>

      {error ? (
        <p className="runs-error" role="alert">
          {error}
        </p>
      ) : null}

      <div className="runs-table" role="table" aria-label="Runs">
        <div className="runs-table-head" role="row">
          <span role="columnheader">Workflow</span>
          <span role="columnheader">Flow</span>
          <span role="columnheader">Status</span>
        </div>
        <div className="runs-table-body" role="rowgroup">
          {loading ? <p className="runs-empty">Loading runs…</p> : null}
          {!loading && rows.length === 0 ? (
            <p className="runs-empty">
              No matching runs yet. Visibility can lag briefly after a start —
              try again, or open a known workflow id for Describe detail.
            </p>
          ) : null}
          {!loading
            ? rows.map((row) => (
                <Link
                  key={`${row.workflow_id}:${row.run_id}`}
                  to={`/runs/${encodeURIComponent(row.workflow_id)}?run_id=${encodeURIComponent(row.run_id)}`}
                  className="run-row"
                  role="row"
                >
                  <span className="run-row-main" role="cell">
                    <span className="run-glyph" aria-hidden="true" />
                    <span>
                      <span className="run-name">{row.workflow_id}</span>
                      <span className="run-meta">
                        Started {formatWhen(row.start_time)} · {row.workflow_type}
                      </span>
                    </span>
                  </span>
                  <span className="run-flow" role="cell">
                    <span className="run-flow-id">{row.flow_id ?? '—'}</span>
                    <span className="run-meta">
                      {row.flow_version ? `v${row.flow_version}` : '—'}
                    </span>
                  </span>
                  <span className="run-status" role="cell">
                    <span className={statusClass(row.status)}>
                      {row.status ?? 'Unknown'}
                    </span>
                  </span>
                </Link>
              ))
            : null}
        </div>
      </div>
    </main>
  )
}
