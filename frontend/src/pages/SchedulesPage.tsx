import { useEffect, useState } from 'react'
import {
  type FlowListItem,
  type SchedulePreview,
  type ScheduleRecord,
  WORKSPACE_LABEL,
  createSchedule,
  listFlows,
  listSchedules,
  previewSchedule,
} from '../api'
import './SchedulesPage.css'

function formatFire(iso: string): string {
  const dt = new Date(iso)
  if (Number.isNaN(dt.getTime())) {
    return iso
  }
  return new Intl.DateTimeFormat('en-IN', {
    timeZone: 'Asia/Kolkata',
    weekday: 'short',
    year: 'numeric',
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
    timeZoneName: 'short',
  }).format(dt)
}

function pad2(n: number): string {
  return String(n).padStart(2, '0')
}

export function SchedulesPage() {
  const [rows, setRows] = useState<ScheduleRecord[]>([])
  const [published, setPublished] = useState<FlowListItem[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [showForm, setShowForm] = useState(false)

  const [name, setName] = useState('Nightly sync')
  const [flowId, setFlowId] = useState('')
  const [flowVersion, setFlowVersion] = useState<number | ''>('')
  const [timezone, setTimezone] = useState('Asia/Kolkata')
  const [hour, setHour] = useState(2)
  const [minute, setMinute] = useState(0)
  const [overlap] = useState<'skip'>('skip')
  const [preview, setPreview] = useState<SchedulePreview | null>(null)
  const [previewing, setPreviewing] = useState(false)
  const [creating, setCreating] = useState(false)
  const [created, setCreated] = useState<ScheduleRecord | null>(null)

  function refreshList() {
    setLoading(true)
    setError(null)
    Promise.all([
      listSchedules().catch(() => [] as ScheduleRecord[]),
      listFlows({ status: 'published' }),
    ])
      .then(([schedules, flows]) => {
        setRows(schedules)
        setPublished(flows)
        if (!flowId && flows[0]) {
          setFlowId(flows[0].id)
          setFlowVersion(flows[0].latest_version ?? 1)
        }
      })
      .catch((err: unknown) => {
        setError(err instanceof Error ? err.message : 'Failed to load schedules')
      })
      .finally(() => setLoading(false))
  }

  useEffect(() => {
    refreshList()
  }, [])

  useEffect(() => {
    const selected = published.find((f) => f.id === flowId)
    if (selected?.latest_version != null) {
      setFlowVersion(selected.latest_version)
    }
  }, [flowId, published])

  async function onPreview() {
    setPreviewing(true)
    setError(null)
    try {
      const result = await previewSchedule({
        timezone,
        hour,
        minute,
        overlap,
        count: 5,
      })
      setPreview(result)
    } catch (err: unknown) {
      setPreview(null)
      setError(err instanceof Error ? err.message : 'Preview failed')
    } finally {
      setPreviewing(false)
    }
  }

  async function onCreate() {
    if (!flowId || flowVersion === '') {
      setError('Choose a published flow version')
      return
    }
    setCreating(true)
    setError(null)
    try {
      const record = await createSchedule({
        name: name.trim() || 'Untitled schedule',
        flow_id: flowId,
        flow_version: Number(flowVersion),
        timezone,
        hour,
        minute,
        overlap,
      })
      setCreated(record)
      setShowForm(false)
      refreshList()
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Could not create schedule')
    } finally {
      setCreating(false)
    }
  }

  return (
    <main className="schedules-page">
      <div className="schedules-header">
        <div>
          <h1>Schedules</h1>
          <p className="schedules-lede">
            Temporal Schedules for {WORKSPACE_LABEL} · pinned flow versions
          </p>
        </div>
        <button
          type="button"
          className="btn-copper"
          onClick={() => {
            setShowForm(true)
            setCreated(null)
            setPreview(null)
            void onPreview()
          }}
        >
          + New schedule
        </button>
      </div>

      {error ? <p className="schedules-error">{error}</p> : null}

      {created ? (
        <div className="schedules-banner" role="status">
          <strong>Created {created.name}</strong>
          <span>
            Temporal Schedule <code>{created.schedule_id}</code> · overlap{' '}
            {created.overlap_policy}
          </span>
          {created.next_action_times.length > 0 ? (
            <ul className="fire-list">
              {created.next_action_times.slice(0, 5).map((iso) => (
                <li key={iso}>{formatFire(iso)}</li>
              ))}
            </ul>
          ) : null}
        </div>
      ) : null}

      {showForm ? (
        <section className="schedule-form" aria-label="New schedule">
          <h2>New schedule</h2>
          <p className="form-lede">
            Daily cadence via Temporal Schedule APIs — Skip if previous run is
            still open.
          </p>

          <div className="form-grid">
            <label>
              Name
              <input
                value={name}
                onChange={(e) => setName(e.target.value)}
                autoComplete="off"
              />
            </label>

            <label>
              Flow version
              <select
                value={flowId}
                onChange={(e) => setFlowId(e.target.value)}
              >
                {published.length === 0 ? (
                  <option value="">No published flows</option>
                ) : null}
                {published.map((flow) => (
                  <option key={flow.id} value={flow.id}>
                    {flow.name} · v{flow.latest_version}
                  </option>
                ))}
              </select>
            </label>

            <label>
              Version pin
              <input
                type="number"
                min={1}
                value={flowVersion}
                onChange={(e) =>
                  setFlowVersion(
                    e.target.value === '' ? '' : Number(e.target.value),
                  )
                }
              />
            </label>

            <label>
              Timezone
              <input
                value={timezone}
                onChange={(e) => setTimezone(e.target.value)}
                placeholder="Asia/Kolkata"
                autoComplete="off"
              />
            </label>

            <label>
              Hour
              <input
                type="number"
                min={0}
                max={23}
                value={hour}
                onChange={(e) => setHour(Number(e.target.value))}
              />
            </label>

            <label>
              Minute
              <input
                type="number"
                min={0}
                max={59}
                value={minute}
                onChange={(e) => setMinute(Number(e.target.value))}
              />
            </label>

            <label className="span-2">
              Overlap
              <select value={overlap} disabled>
                <option value="skip">Skip if previous running</option>
              </select>
            </label>
          </div>

          <div className="cadence-chip" aria-live="polite">
            Daily {pad2(hour)}:{pad2(minute)} · {timezone} · Skip overlap
          </div>

          <div className="preview-block">
            <div className="preview-head">
              <h3>Preview next fires</h3>
              <button
                type="button"
                className="btn-ghost"
                onClick={() => void onPreview()}
                disabled={previewing}
              >
                {previewing ? 'Refreshing…' : 'Refresh preview'}
              </button>
            </div>
            {preview?.next_action_times.length ? (
              <ul className="fire-list">
                {preview.next_action_times.map((iso) => (
                  <li key={iso}>{formatFire(iso)}</li>
                ))}
              </ul>
            ) : (
              <p className="schedules-empty">Preview will list the next daily fires.</p>
            )}
            {preview ? (
              <p className="preview-meta">
                Overlap maps to Temporal <code>{preview.overlap_policy}</code>
              </p>
            ) : null}
          </div>

          <div className="form-actions">
            <button
              type="button"
              className="btn-ghost"
              onClick={() => setShowForm(false)}
            >
              Cancel
            </button>
            <button
              type="button"
              className="btn-copper"
              onClick={() => void onCreate()}
              disabled={creating || published.length === 0}
            >
              {creating ? 'Creating…' : 'Create schedule'}
            </button>
          </div>
        </section>
      ) : null}

      <section className="schedules-list" aria-label="Schedules list">
        {loading ? (
          <p className="schedules-empty">Loading schedules…</p>
        ) : rows.length === 0 ? (
          <p className="schedules-empty">
            No schedules yet. Create a daily Asia/Kolkata schedule for a
            published flow version.
          </p>
        ) : (
          <div className="schedules-table">
            <div className="schedules-table-head">
              <span>Schedule</span>
              <span>Next fires</span>
            </div>
            <div className="schedules-table-body">
              {rows.map((row) => (
                <div key={row.schedule_id} className="schedule-row">
                  <div>
                    <span className="schedule-name">{row.name}</span>
                    <span className="schedule-meta">
                      {row.timezone} · {row.overlap_policy}
                      {row.paused ? ' · paused' : ''} · {row.schedule_id}
                    </span>
                  </div>
                  <div className="schedule-next">
                    {row.next_action_times[0]
                      ? formatFire(row.next_action_times[0])
                      : '—'}
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}
      </section>
    </main>
  )
}
