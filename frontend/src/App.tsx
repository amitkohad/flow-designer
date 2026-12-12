import { useEffect, useState } from 'react'
import './App.css'

const API_BASE = import.meta.env.VITE_API_BASE ?? 'http://127.0.0.1:8000'

type HelloResponse = {
  message: string
  temporal: string
}

type BffState =
  | { status: 'idle' | 'loading' }
  | { status: 'ok'; data: HelloResponse }
  | { status: 'error'; detail: string }

function App() {
  const [bff, setBff] = useState<BffState>({ status: 'idle' })

  useEffect(() => {
    let cancelled = false
    setBff({ status: 'loading' })

    fetch(`${API_BASE}/api/hello`)
      .then(async (res) => {
        if (!res.ok) {
          throw new Error(`HTTP ${res.status}`)
        }
        return (await res.json()) as HelloResponse
      })
      .then((data) => {
        if (!cancelled) {
          setBff({ status: 'ok', data })
        }
      })
      .catch((err: unknown) => {
        if (!cancelled) {
          const detail =
            err instanceof Error ? err.message : 'BFF unreachable'
          setBff({ status: 'error', detail })
        }
      })

    return () => {
      cancelled = true
    }
  }, [])

  return (
    <main className="shell">
      <header className="brand">
        <p className="brand-mark">Flowforge</p>
        <h1>Designer shell</h1>
        <p className="lede">
          React SPA bootstrap for Flows, canvas, and ops surfaces. Temporal
          Cloud wiring comes in later stories.
        </p>
      </header>

      <section className="status" aria-live="polite">
        <h2>BFF hello</h2>
        {bff.status === 'loading' || bff.status === 'idle' ? (
          <p>Checking API…</p>
        ) : null}
        {bff.status === 'ok' ? (
          <p>
            {bff.data.message}{' '}
            <code>temporal={bff.data.temporal}</code>
          </p>
        ) : null}
        {bff.status === 'error' ? (
          <p className="muted">
            SPA is up. Start the BFF with <code>./scripts/start-api.sh</code>{' '}
            ({bff.detail}).
          </p>
        ) : null}
      </section>
    </main>
  )
}

export default App
