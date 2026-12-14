import { FormEvent, useEffect, useState } from 'react'
import {
  type ConnectorCatalogItem,
  WORKSPACE_LABEL,
  clearConnectorCredentials,
  configureConnector,
  listConnectors,
} from '../api'
import './ConnectorsCatalog.css'

function authLabel(status: ConnectorCatalogItem['auth_status']): string {
  if (status === 'configured') {
    return 'Configured'
  }
  if (status === 'not_required') {
    return 'No auth required'
  }
  return 'Not configured'
}

function authClass(status: ConnectorCatalogItem['auth_status']): string {
  if (status === 'configured') {
    return 'status-pill status-configured'
  }
  if (status === 'not_required') {
    return 'status-pill status-ready'
  }
  return 'status-pill status-pending'
}

export function ConnectorsCatalog() {
  const [rows, setRows] = useState<ConnectorCatalogItem[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [active, setActive] = useState<ConnectorCatalogItem | null>(null)
  const [formValues, setFormValues] = useState<Record<string, string>>({})
  const [saving, setSaving] = useState(false)
  const [notice, setNotice] = useState<string | null>(null)

  async function reload() {
    setLoading(true)
    setError(null)
    try {
      const data = await listConnectors()
      setRows(data)
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Failed to load connectors')
      setRows([])
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    void reload()
  }, [])

  function openConfigure(row: ConnectorCatalogItem) {
    setNotice(null)
    setActive(row)
    const initial: Record<string, string> = {}
    for (const field of row.fields) {
      if (!field.secret) {
        const existing = row.config[field.key]
        initial[field.key] =
          typeof existing === 'string' ? existing : ''
      } else {
        initial[field.key] = ''
      }
    }
    setFormValues(initial)
  }

  function closeConfigure() {
    setActive(null)
    setFormValues({})
  }

  async function persistConfigure(credentials: Record<string, string>) {
    if (!active) {
      return
    }
    setSaving(true)
    setError(null)
    setNotice(null)
    try {
      const updated = await configureConnector(active.type, { credentials })
      setRows((prev) =>
        prev.map((row) => (row.type === updated.type ? updated : row)),
      )
      setNotice(
        updated.auth_status === 'configured'
          ? 'Credentials saved in the secret store (not Temporal).'
          : 'Connector marked ready.',
      )
      setActive(updated)
      setFormValues((prev) => {
        const next = { ...prev }
        for (const field of updated.fields) {
          if (field.secret) {
            next[field.key] = ''
          }
        }
        return next
      })
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Could not save credentials')
    } finally {
      setSaving(false)
    }
  }

  async function onSave(event: FormEvent) {
    event.preventDefault()
    await persistConfigure(formValues)
  }

  async function onClear() {
    if (!active) {
      return
    }
    setSaving(true)
    setError(null)
    setNotice(null)
    try {
      const updated = await clearConnectorCredentials(active.type)
      setRows((prev) =>
        prev.map((row) => (row.type === updated.type ? updated : row)),
      )
      setActive(updated)
      setNotice('Credentials cleared from the secret store.')
      setFormValues({})
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Could not clear credentials')
    } finally {
      setSaving(false)
    }
  }

  return (
    <main className="connectors-home">
      <div className="connectors-header">
        <div>
          <h1>Connectors</h1>
          <p className="connectors-lede">
            MVP pack for {WORKSPACE_LABEL} · credentials live in the secret store
          </p>
        </div>
      </div>

      {error ? (
        <p className="connectors-error" role="alert">
          {error}
        </p>
      ) : null}
      {notice ? (
        <p className="connectors-notice" role="status">
          {notice}
        </p>
      ) : null}

      <div className="connectors-table" role="table" aria-label="Connectors">
        <div className="connectors-table-head" role="row">
          <span role="columnheader">Connector</span>
          <span role="columnheader">Auth</span>
          <span role="columnheader">Actions</span>
        </div>
        <div className="connectors-table-body" role="rowgroup">
          {loading ? <p className="connectors-empty">Loading connectors…</p> : null}
          {!loading && rows.length === 0 ? (
            <p className="connectors-empty">No connectors in the MVP pack.</p>
          ) : null}
          {!loading
            ? rows.map((row) => (
                <div key={row.type} className="connector-row" role="row">
                  <span className="connector-row-main" role="cell">
                    <span className="connector-glyph" aria-hidden="true" />
                    <span>
                      <span className="connector-name">{row.title}</span>
                      <span className="connector-meta">{row.description}</span>
                    </span>
                  </span>
                  <span className="connector-auth" role="cell">
                    <span className={authClass(row.auth_status)}>
                      {authLabel(row.auth_status)}
                    </span>
                  </span>
                  <span className="connector-actions" role="cell">
                    <button
                      type="button"
                      className="btn-configure"
                      onClick={() => openConfigure(row)}
                    >
                      Configure
                    </button>
                  </span>
                </div>
              ))
            : null}
        </div>
      </div>

      {active ? (
        <div
          className="configure-backdrop"
          role="presentation"
          onClick={closeConfigure}
        >
          <div
            className="configure-panel"
            role="dialog"
            aria-modal="true"
            aria-labelledby="configure-title"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="configure-head">
              <div>
                <h2 id="configure-title">Configure {active.title}</h2>
                <p className="configure-lede">
                  Activity <code>{active.activity_name}</code> · secrets stay out of
                  Temporal payloads and Visibility
                </p>
              </div>
              <button
                type="button"
                className="btn-ghost"
                onClick={closeConfigure}
              >
                Close
              </button>
            </div>

            {active.auth_mode === 'none' ? (
              <div className="configure-body">
                <p className="configure-hint">
                  This connector does not require credentials. Mark it ready for the
                  catalog.
                </p>
                <div className="configure-actions">
                  <button
                    type="button"
                    className="btn-copper"
                    disabled={saving || active.auth_status === 'not_required'}
                    onClick={() => void persistConfigure({})}
                  >
                    {active.auth_status === 'not_required'
                      ? 'Ready'
                      : saving
                        ? 'Saving…'
                        : 'Mark ready'}
                  </button>
                </div>
              </div>
            ) : (
              <form className="configure-body" onSubmit={onSave}>
                {active.has_secret ? (
                  <p className="configure-hint">
                    Credentials are stored. Leave secret fields blank to keep the
                    current values.
                  </p>
                ) : null}
                {active.fields.map((field) => (
                  <label key={field.key} className="configure-field">
                    <span>
                      {field.label}
                      {field.required ? ' *' : ''}
                    </span>
                    <input
                      type={field.input === 'password' ? 'password' : 'text'}
                      name={field.key}
                      value={formValues[field.key] ?? ''}
                      placeholder={
                        field.secret && active.has_secret
                          ? '•••••••• (unchanged if blank)'
                          : field.placeholder
                      }
                      autoComplete="off"
                      required={
                        field.required &&
                        field.secret &&
                        !active.has_secret
                      }
                      onChange={(e) =>
                        setFormValues((prev) => ({
                          ...prev,
                          [field.key]: e.target.value,
                        }))
                      }
                    />
                  </label>
                ))}
                <div className="configure-actions">
                  <button
                    type="submit"
                    className="btn-copper"
                    disabled={saving}
                  >
                    {saving ? 'Saving…' : 'Save credentials'}
                  </button>
                  {active.has_secret ? (
                    <button
                      type="button"
                      className="btn-ghost"
                      disabled={saving}
                      onClick={() => void onClear()}
                    >
                      Clear secrets
                    </button>
                  ) : null}
                </div>
              </form>
            )}
          </div>
        </div>
      ) : null}
    </main>
  )
}
