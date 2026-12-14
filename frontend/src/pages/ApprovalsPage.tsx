import { useState, type FormEvent } from 'react'
import { ApiError, submitApprovalDecision, type ApprovalDecision } from '../api'
import './ApprovalsPage.css'

const DEMO_TASK = {
  id: 'demo-approve-vendor',
  title: 'Approve vendor for Globex',
  runContext: 'Vendor onboarding · waiting on Human approval',
}

export function ApprovalsPage() {
  const [decision, setDecision] = useState<ApprovalDecision>('approve')
  const [note, setNote] = useState('')
  const [busy, setBusy] = useState(false)
  const [forbidden, setForbidden] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [confirmed, setConfirmed] = useState<string | null>(null)

  async function onSubmit(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    setForbidden(false)
    setError(null)
    setConfirmed(null)
    try {
      const result = await submitApprovalDecision({
        taskId: DEMO_TASK.id,
        decision,
        note: note.trim() || undefined,
      })
      setConfirmed(
        `Decision ${result.decision} recorded for ${result.task_id} by ${result.actor}.`,
      )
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

  return (
    <main className="approvals-page">
      <div className="approvals-header">
        <div>
          <h1>Approvals</h1>
          <p className="approvals-lede">
            Review open human tasks and submit Approve or Reject.
          </p>
        </div>
      </div>

      <article className="approval-task" aria-labelledby="approval-task-title">
        <h2 id="approval-task-title">{DEMO_TASK.title}</h2>
        <p className="approval-context">{DEMO_TASK.runContext}</p>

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
    </main>
  )
}
