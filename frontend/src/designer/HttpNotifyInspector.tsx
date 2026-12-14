import './MergeJoinInspector.css'

export type HttpNodeConfig = {
  method: string
  url: string
  retry_preset: string
  use_connector_secret: boolean
}

export type NotifyNodeConfig = {
  channel: 'slack' | 'email'
  message: string
  to: string
  subject: string
  retry_preset: string
  use_connector_secret: boolean
}

const RETRY_PRESETS = [
  { value: 'default', label: 'Default (3 attempts)' },
  { value: 'aggressive', label: 'Aggressive (5 attempts)' },
  { value: 'none', label: 'No retry' },
] as const

const HTTP_METHODS = ['GET', 'POST', 'PUT', 'PATCH', 'DELETE'] as const

type HttpInspectorProps = {
  nodeId: string
  title: string
  config: HttpNodeConfig
  onChange: (next: HttpNodeConfig) => void
  onClose: () => void
}

type NotifyInspectorProps = {
  nodeId: string
  title: string
  config: NotifyNodeConfig
  onChange: (next: NotifyNodeConfig) => void
  onClose: () => void
}

export function HttpNodeInspector({
  nodeId,
  title,
  config,
  onChange,
  onClose,
}: HttpInspectorProps) {
  return (
    <aside
      className="ff-join-inspector"
      data-testid="http-node-inspector"
      data-node-id={nodeId}
      aria-label="HTTP connector fields"
    >
      <header className="ff-join-inspector__header">
        <div>
          <p className="ff-join-inspector__eyebrow">HTTP</p>
          <h2 className="ff-join-inspector__title">{title}</h2>
          <p className="ff-join-inspector__meta">
            Secret headers load from the connector store at run time
          </p>
        </div>
        <button
          type="button"
          className="ff-join-inspector__close"
          aria-label="Close inspector"
          onClick={onClose}
        >
          ×
        </button>
      </header>

      <section className="ff-join-inspector__section" aria-label="Request">
        <h3>Request</h3>
        <label className="ff-join-inspector__field">
          Method
          <select
            value={config.method}
            onChange={(e) =>
              onChange({ ...config, method: e.target.value.toUpperCase() })
            }
            aria-label="HTTP method"
          >
            {HTTP_METHODS.map((m) => (
              <option key={m} value={m}>
                {m}
              </option>
            ))}
          </select>
        </label>
        <label className="ff-join-inspector__field">
          URL
          <input
            type="url"
            value={config.url}
            placeholder="https://api.example.com/…"
            onChange={(e) => onChange({ ...config, url: e.target.value })}
            aria-label="HTTP URL"
          />
        </label>
      </section>

      <section className="ff-join-inspector__section" aria-label="Retries">
        <h3>Retry preset</h3>
        <div className="ff-join-inspector__modes" role="radiogroup">
          {RETRY_PRESETS.map((preset) => (
            <label key={preset.value} className="ff-join-inspector__mode">
              <input
                type="radio"
                name={`http-retry-${nodeId}`}
                value={preset.value}
                checked={config.retry_preset === preset.value}
                onChange={() =>
                  onChange({ ...config, retry_preset: preset.value })
                }
              />
              <span>{preset.label}</span>
            </label>
          ))}
        </div>
      </section>

      <section className="ff-join-inspector__section" aria-label="Secrets">
        <h3>Auth</h3>
        <label className="ff-join-inspector__check">
          <input
            type="checkbox"
            checked={config.use_connector_secret}
            onChange={(e) =>
              onChange({
                ...config,
                use_connector_secret: e.target.checked,
              })
            }
          />
          <span>Use HTTP connector secret headers from store</span>
        </label>
      </section>
    </aside>
  )
}

export function NotifyNodeInspector({
  nodeId,
  title,
  config,
  onChange,
  onClose,
}: NotifyInspectorProps) {
  return (
    <aside
      className="ff-join-inspector"
      data-testid="notify-node-inspector"
      data-node-id={nodeId}
      aria-label="Notify connector fields"
    >
      <header className="ff-join-inspector__header">
        <div>
          <p className="ff-join-inspector__eyebrow">Notify</p>
          <h2 className="ff-join-inspector__title">{title}</h2>
          <p className="ff-join-inspector__meta">
            Email / Slack token comes from the secret store
          </p>
        </div>
        <button
          type="button"
          className="ff-join-inspector__close"
          aria-label="Close inspector"
          onClick={onClose}
        >
          ×
        </button>
      </header>

      <section className="ff-join-inspector__section" aria-label="Channel">
        <h3>Channel</h3>
        <div className="ff-join-inspector__modes" role="radiogroup">
          {(['slack', 'email'] as const).map((channel) => (
            <label key={channel} className="ff-join-inspector__mode">
              <input
                type="radio"
                name={`notify-channel-${nodeId}`}
                value={channel}
                checked={config.channel === channel}
                onChange={() => onChange({ ...config, channel })}
              />
              <span>{channel === 'slack' ? 'Slack' : 'Email'}</span>
            </label>
          ))}
        </div>
      </section>

      <section className="ff-join-inspector__section" aria-label="Message">
        <h3>Message</h3>
        <label className="ff-join-inspector__field">
          {config.channel === 'email' ? 'To' : 'Channel / recipient'}
          <input
            type="text"
            value={config.to}
            placeholder={
              config.channel === 'email' ? 'ops@acme.example' : '#ops-alerts'
            }
            onChange={(e) => onChange({ ...config, to: e.target.value })}
            aria-label="Notify recipient"
          />
        </label>
        {config.channel === 'email' ? (
          <label className="ff-join-inspector__field">
            Subject
            <input
              type="text"
              value={config.subject}
              onChange={(e) =>
                onChange({ ...config, subject: e.target.value })
              }
              aria-label="Email subject"
            />
          </label>
        ) : null}
        <label className="ff-join-inspector__field">
          Body
          <textarea
            value={config.message}
            rows={4}
            placeholder="Notification text…"
            onChange={(e) => onChange({ ...config, message: e.target.value })}
            aria-label="Notify message"
          />
        </label>
      </section>

      <section className="ff-join-inspector__section" aria-label="Retries">
        <h3>Retry preset</h3>
        <div className="ff-join-inspector__modes" role="radiogroup">
          {RETRY_PRESETS.map((preset) => (
            <label key={preset.value} className="ff-join-inspector__mode">
              <input
                type="radio"
                name={`notify-retry-${nodeId}`}
                value={preset.value}
                checked={config.retry_preset === preset.value}
                onChange={() =>
                  onChange({ ...config, retry_preset: preset.value })
                }
              />
              <span>{preset.label}</span>
            </label>
          ))}
        </div>
      </section>

      <section className="ff-join-inspector__section" aria-label="Secrets">
        <label className="ff-join-inspector__check">
          <input
            type="checkbox"
            checked={config.use_connector_secret}
            onChange={(e) =>
              onChange({
                ...config,
                use_connector_secret: e.target.checked,
              })
            }
          />
          <span>Use Email/Slack connector credentials from store</span>
        </label>
      </section>
    </aside>
  )
}

export function getHttpNodeConfig(data: Record<string, unknown>): HttpNodeConfig {
  const method =
    typeof data.method === 'string' && data.method.trim()
      ? data.method.toUpperCase()
      : 'GET'
  return {
    method,
    url: typeof data.url === 'string' ? data.url : '',
    retry_preset:
      typeof data.retry_preset === 'string' ? data.retry_preset : 'default',
    use_connector_secret: Boolean(data.use_connector_secret),
  }
}

export function getNotifyNodeConfig(
  data: Record<string, unknown>,
): NotifyNodeConfig {
  const channel = data.channel === 'email' ? 'email' : 'slack'
  return {
    channel,
    message: typeof data.message === 'string' ? data.message : '',
    to:
      typeof data.to === 'string'
        ? data.to
        : typeof data.recipient === 'string'
          ? data.recipient
          : '',
    subject:
      typeof data.subject === 'string'
        ? data.subject
        : 'Flowforge notification',
    retry_preset:
      typeof data.retry_preset === 'string' ? data.retry_preset : 'default',
    use_connector_secret:
      data.use_connector_secret === undefined
        ? true
        : Boolean(data.use_connector_secret),
  }
}
