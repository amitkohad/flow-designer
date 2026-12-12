import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import {
  type FlowListItem,
  type FlowStatus,
  WORKSPACE_LABEL,
  listFlows,
  createFlow,
} from '../api'
import './FlowsHome.css'

function formatUpdated(iso: string): string {
  const then = new Date(iso).getTime()
  if (Number.isNaN(then)) {
    return 'Updated recently'
  }
  const diffMs = Date.now() - then
  const minutes = Math.max(1, Math.round(diffMs / 60_000))
  if (minutes < 60) {
    return `Updated ${minutes}m ago`
  }
  const hours = Math.round(minutes / 60)
  if (hours < 48) {
    return `Updated ${hours}h ago`
  }
  const days = Math.round(hours / 24)
  return `Updated ${days}d ago`
}

function statusLabel(row: FlowListItem): string {
  if (row.status === 'published' && row.latest_version != null) {
    return `Published v${row.latest_version}`
  }
  return 'Draft'
}

export function FlowsHome() {
  const navigate = useNavigate()
  const [query, setQuery] = useState('')
  const [status, setStatus] = useState<'all' | FlowStatus>('all')
  const [rows, setRows] = useState<FlowListItem[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [creating, setCreating] = useState(false)

  useEffect(() => {
    let cancelled = false
    const handle = window.setTimeout(() => {
      setLoading(true)
      setError(null)
      listFlows({ q: query, status })
        .then((data) => {
          if (!cancelled) {
            setRows(data)
          }
        })
        .catch((err: unknown) => {
          if (!cancelled) {
            setError(err instanceof Error ? err.message : 'Failed to load flows')
            setRows([])
          }
        })
        .finally(() => {
          if (!cancelled) {
            setLoading(false)
          }
        })
    }, query ? 180 : 0)

    return () => {
      cancelled = true
      window.clearTimeout(handle)
    }
  }, [query, status])

  async function onNewFlow() {
    setCreating(true)
    setError(null)
    try {
      const draft = await createFlow('Untitled flow')
      navigate(`/flows/${draft.id}`)
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Could not create flow')
    } finally {
      setCreating(false)
    }
  }

  return (
    <main className="flows-home">
      <div className="flows-header">
        <div>
          <h1>Flows</h1>
          <p className="flows-lede">
            Versioned definitions for {WORKSPACE_LABEL} · Prod
          </p>
        </div>
        <button
          type="button"
          className="btn-copper"
          onClick={onNewFlow}
          disabled={creating}
        >
          {creating ? 'Creating…' : '+ New flow'}
        </button>
      </div>

      <div className="flows-filters">
        <label className="search-field">
          <span className="sr-only">Search flows</span>
          <input
            type="search"
            placeholder="Search flows…"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            autoComplete="off"
          />
        </label>
        <label className="filter-select">
          <span className="sr-only">Status</span>
          <select
            value={status}
            onChange={(e) => setStatus(e.target.value as 'all' | FlowStatus)}
            aria-label="Status filter"
          >
            <option value="all">Status: All</option>
            <option value="draft">Status: Draft</option>
            <option value="published">Status: Published</option>
          </select>
        </label>
      </div>

      {error ? (
        <p className="flows-error" role="alert">
          {error}
        </p>
      ) : null}

      <div className="flows-table" role="table" aria-label="Flows">
        <div className="flows-table-head" role="row">
          <span role="columnheader">Flow</span>
          <span role="columnheader">Status</span>
        </div>
        <div className="flows-table-body" role="rowgroup">
          {loading ? (
            <p className="flows-empty">Loading flows…</p>
          ) : null}
          {!loading && rows.length === 0 ? (
            <p className="flows-empty">
              No matching flows. Try another search or create a new flow.
            </p>
          ) : null}
          {!loading
            ? rows.map((row) => (
                <Link
                  key={row.id}
                  to={`/flows/${row.id}`}
                  className="flow-row"
                  role="row"
                >
                  <span className="flow-row-main" role="cell">
                    <span className="flow-glyph" aria-hidden="true" />
                    <span>
                      <span className="flow-name">{row.name}</span>
                      <span className="flow-meta">
                        {formatUpdated(row.updated_at)}
                      </span>
                    </span>
                  </span>
                  <span className="flow-status" role="cell">
                    <span
                      className={
                        row.status === 'published'
                          ? 'status-pill status-published'
                          : 'status-pill status-draft'
                      }
                    >
                      {statusLabel(row)}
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
