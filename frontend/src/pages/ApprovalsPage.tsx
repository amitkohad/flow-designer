import { useCallback, useEffect, useState, type FormEvent } from 'react'
import {
  ApiError,
  DEFAULT_TENANT_ID,
  WORKSPACE_LABEL,
  getApproval,
  listApprovals,
  submitApprovalDecision,
  type ApprovalDecision,
  type HumanTask,
} from '../api'
import './ApprovalsPage.css'

function runContext(task: HumanTask): string {
  const title = task.label?.trim() || 'Human approval'
  const bits = [
    title,
    `flow ${task.flow_id}`,
    `v${task.flow_version}`,
    `run ${task.workflow_id}`,
  ]
  return bits.join(' · ')
}

export function ApprovalsPage() {
  const [statusFilter, setStatusFilter] = useState<'open' | 'completed' | 'all'>(
    'open',
  )
  const [tasks, setTasks] = useState<HumanTask[]>([])
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [selected, setSelected] = useState<HumanTask | null>(null)
  const [loading, setLoading] = useState(true)
  const [listError, setListError] = useState<string | null>(null)

  const [decision, setDecision] = useState<ApprovalDecision>('approve')
  const [note, setNote] = useState('')
  const [busy, setBusy] = useState(false)
  const [forbidden, setForbidden] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [confirmed, setConfirmed] = useState<string | null>(null)

  const refreshList = useCallback(async () => {
    setLoading(true)
    setListError(null)
    try {
      const rows = await listApprovals({
        tenantId: DEFAULT_TENANT_ID,
        status: statusFilter,
      })
      setTasks(rows)
      setSelectedId((prev) => {
        if (prev && rows.some((r) => r.id === prev)) {
          return prev
        }
        return rows[0]?.id ?? null
      })
    } catch (err) {
      setTasks([])
      setSelectedId(null)
      setListError(err instanceof Error ? err.message : 'Failed to load approvals')
    } finally {
      setLoading(false)
    }
  }, [statusFilter])

  useEffect(() => {
    void refreshList()
  }, [refreshList])

  useEffect(() => {
    if (!selectedId) {
      setSelected(null)
      return
    }
    let cancelled = false
    getApproval(selectedId)
      .then((row) => {
        if (!cancelled) {
          setSelected(row)
        }
      })
      .catch(() => {
        if (!cancelled) {
          setSelected(tasks.find((t) => t.id === selectedId) ?? null)
        }
      })
    return () => {
      cancelled = true
    }
  }, [selectedId, tasks])

  async function onSubmit(event: FormEvent) {
    event.preventDefault()
    if (!selected) {
      return
    }
    setBusy(true)
    setForbidden(false)
    setError(null)
    setConfirmed(null)
    try {
      const result = await submitApprovalDecision({
        taskId: selected.id,
        decision,
        note: note.trim() || undefined,
      })
      setConfirmed(
        `Decision ${result.decision} submitted` +
          (result.workflow_id ? ` on run ${result.workflow_id}` : '') +
          ` by ${result.actor}. Temporal Update accepted.`,
      )
      setNote('')
      await refreshList()
      const refreshed = await getApproval(selected.id)
      setSelected(refreshed)
    } catch (err) {
      if (err instanceof ApiError && err.isForbidden) {
        setForbidden(true)
        setError('Forbidden — Approver role required to submit a decision.')
      } else {
        setError(err instanceof Error ? err.message : 'Submit failed')
      }
    } finally {
      setBusy(false)
    }
  }

  const canSubmit = selected?.status === 'open'

  return (
    <main className="approvals-page">
      <div className="approvals-header">
        <div>
          <h1>Approvals</h1>
          <p className="approvals-lede">
            Human tasks for {WORKSPACE_LABEL} · waiting Workflows surface here
            until you Approve or Reject.
          </p>
        </div>
        <label className="approvals-filter">
          <span className="sr-only">Status filter</span>
          <select
            value={statusFilter}
            onChange={(e) =>
              setStatusFilter(e.target.value as 'open' | 'completed' | 'all')
            }
          >
            <option value="open">Open</option>
            <option value="completed">Completed</option>
            <option value="all">All</option>
          </select>
        </label>
      </div>

      <div className="approvals-layout">
        <section className="approvals-list" aria-label="Approval tasks">
          {loading ? <p className="approvals-muted">Loading…</p> : null}
          {listError ? (
            <p className="approval-error" role="alert">
              {listError}
            </p>
          ) : null}
          {!loading && !listError && tasks.length === 0 ? (
            <p className="approvals-muted">No approval tasks in this filter.</p>
          ) : null}
          <ul className="approvals-rows">
            {tasks.map((task) => {
              const active = task.id === selectedId
              return (
                <li key={task.id}>
                  <button
                    type="button"
                    className={
                      active ? 'approval-row approval-row-active' : 'approval-row'
                    }
                    onClick={() => {
                      setSelectedId(task.id)
                      setConfirmed(null)
                      setError(null)
                      setForbidden(false)
                      setDecision('approve')
                      setNote('')
                    }}
                  >
                    <span className="approval-row-title">
                      {task.label?.trim() || 'Human approval'}
                    </span>
                    <span className="approval-row-meta">
                      <span
                        className={
                          task.status === 'open'
                            ? 'status-pill status-open'
                            : 'status-pill status-completed'
                        }
                      >
                        {task.status}
                      </span>
                      <span>{task.workflow_id}</span>
                    </span>
                  </button>
                </li>
              )
            })}
          </ul>
        </section>

        <section className="approvals-detail" aria-live="polite">
          {!selected ? (
            <p className="approvals-muted">Select a task to review and decide.</p>
          ) : (
            <article
              className="approval-task"
              aria-labelledby="approval-task-title"
            >
              <h2 id="approval-task-title">
                {selected.label?.trim() || 'Human approval'}
              </h2>
              <p className="approval-context">{runContext(selected)}</p>
              <dl className="approval-facts">
                <div>
                  <dt>Assignees</dt>
                  <dd>{selected.assignees.join(', ') || '—'}</dd>
                </div>
                <div>
                  <dt>Node</dt>
                  <dd>{selected.node_id}</dd>
                </div>
                <div>
                  <dt>Status</dt>
                  <dd>{selected.status}</dd>
                </div>
              </dl>

              {selected.decision ? (
                <p className="approval-audit" role="status">
                  Decided <strong>{selected.decision.decision}</strong> by{' '}
                  {selected.decision.actor_id} at{' '}
                  {new Date(selected.decision.decided_at).toLocaleString()}
                  {selected.decision.note
                    ? ` — “${selected.decision.note}”`
                    : ''}
                </p>
              ) : null}

              {canSubmit ? (
                <form className="approval-form" onSubmit={onSubmit}>
                  <fieldset className="approval-decision">
                    <legend>Decision</legend>
                    <label>
                      <input
                        type="radio"
                        name="decision"
                        value="approve"
                        checked={decision === 'approve'}
                        onChange={() => setDecision('approve')}
                      />
                      Approve
                    </label>
                    <label>
                      <input
                        type="radio"
                        name="decision"
                        value="reject"
                        checked={decision === 'reject'}
                        onChange={() => setDecision('reject')}
                      />
                      Reject
                    </label>
                  </fieldset>

                  <label className="approval-note">
                    Note
                    <textarea
                      value={note}
                      onChange={(e) => setNote(e.target.value)}
                      rows={3}
                      placeholder="Optional note for the audit trail"
                    />
                  </label>

                  <button type="submit" className="btn-copper" disabled={busy}>
                    {busy ? 'Submitting…' : 'Submit decision'}
                  </button>
                </form>
              ) : (
                <p className="approvals-muted">
                  This task is already completed. Open filter shows waiting runs.
                </p>
              )}

              {forbidden ? (
                <p className="approval-forbidden" role="alert">
                  Forbidden
                </p>
              ) : null}
              {error && !forbidden ? (
                <p className="approval-error" role="alert">
                  {error}
                </p>
              ) : null}
              {error && forbidden ? (
                <p className="approval-forbidden-detail">{error}</p>
              ) : null}
              {confirmed ? (
                <p className="approval-ok" role="status">
                  {confirmed}
                </p>
              ) : null}
            </article>
          )}
        </section>
      </div>
    </main>
  )
}
