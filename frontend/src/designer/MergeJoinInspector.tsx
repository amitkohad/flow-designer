import { useEffect, useState } from 'react'
import {
  JOIN_MODE_OPTIONS,
  minutesToSeconds,
  normalizeJoinPolicy,
  secondsToMinutes,
  type JoinMode,
  type JoinPolicy,
} from './joinPolicy'
import './MergeJoinInspector.css'

type MergeJoinInspectorProps = {
  mergeId: string
  title: string
  inboundCount: number
  policy: JoinPolicy
  onChange: (next: JoinPolicy) => void
  onClose: () => void
}

export function MergeJoinInspector({
  mergeId,
  title,
  inboundCount,
  policy,
  onChange,
  onClose,
}: MergeJoinInspectorProps) {
  const [normalized, setNormalized] = useState(() => normalizeJoinPolicy(policy))

  useEffect(() => {
    setNormalized(normalizeJoinPolicy(policy))
  }, [policy, mergeId])

  function patch(partial: Partial<JoinPolicy>) {
    const next = normalizeJoinPolicy({ ...normalized, ...partial })
    setNormalized(next)
    onChange(next)
  }

  return (
    <aside
      className="ff-join-inspector"
      data-testid="merge-join-inspector"
      data-merge-id={mergeId}
      aria-label="Merge join policy inspector"
    >
      <header className="ff-join-inspector__header">
        <div>
          <p className="ff-join-inspector__eyebrow">Merge</p>
          <h2 className="ff-join-inspector__title">{title}</h2>
          <p className="ff-join-inspector__meta">
            Merges {inboundCount} branches together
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

      <section className="ff-join-inspector__section" aria-label="Join mode">
        <h3>Join mode</h3>
        <div className="ff-join-inspector__modes" role="radiogroup">
          {JOIN_MODE_OPTIONS.map((option) => (
            <label key={option.value} className="ff-join-inspector__mode">
              <input
                type="radio"
                name={`join-mode-${mergeId}`}
                value={option.value}
                checked={normalized.mode === option.value}
                onChange={() => {
                  const nextMode = option.value as JoinMode
                  patch({
                    mode: nextMode,
                    n_of_m:
                      nextMode === 'n_of_m'
                        ? (normalized.n_of_m ?? Math.max(1, inboundCount))
                        : null,
                  })
                }}
              />
              <span>
                <strong>{option.label}</strong>
                <em>{option.description}</em>
              </span>
            </label>
          ))}
        </div>

        {normalized.mode === 'n_of_m' ? (
          <label className="ff-join-inspector__field">
            <span>N of M (M = {inboundCount})</span>
            <input
              type="number"
              min={1}
              max={Math.max(1, inboundCount)}
              value={normalized.n_of_m ?? ''}
              data-testid="join-n-of-m"
              onChange={(event) => {
                const value = event.target.value
                patch({
                  n_of_m: value === '' ? null : Number.parseInt(value, 10),
                })
              }}
            />
          </label>
        ) : null}
      </section>

      <section className="ff-join-inspector__section" aria-label="Failure handling">
        <h3>Failure handling</h3>
        <label className="ff-join-inspector__check">
          <input
            type="checkbox"
            checked={normalized.fail_fast}
            data-testid="join-fail-fast"
            onChange={(event) => patch({ fail_fast: event.target.checked })}
          />
          <span>
            <strong>Fail fast</strong>
            <em>Abort remaining branches on any failure</em>
          </span>
        </label>
        <label className="ff-join-inspector__check">
          <input
            type="checkbox"
            checked={normalized.ignore_failures}
            data-testid="join-ignore-failures"
            onChange={(event) =>
              patch({ ignore_failures: event.target.checked })
            }
          />
          <span>
            <strong>Ignore failures</strong>
            <em>Continue on error (+ optional per-branch)</em>
          </span>
        </label>
      </section>

      <section className="ff-join-inspector__section" aria-label="Timeouts">
        <h3>Timeouts</h3>
        <label className="ff-join-inspector__field">
          <span>Per-branch timeout (minutes)</span>
          <input
            type="number"
            min={0}
            step={1}
            placeholder="e.g. 10"
            value={secondsToMinutes(normalized.per_branch_timeout_seconds)}
            data-testid="join-per-branch-timeout"
            onChange={(event) =>
              patch({
                per_branch_timeout_seconds: minutesToSeconds(event.target.value),
              })
            }
          />
        </label>
        <label className="ff-join-inspector__field">
          <span>Overall join timeout (minutes)</span>
          <input
            type="number"
            min={0}
            step={1}
            placeholder="e.g. 30"
            value={secondsToMinutes(normalized.overall_timeout_seconds)}
            data-testid="join-overall-timeout"
            onChange={(event) =>
              patch({
                overall_timeout_seconds: minutesToSeconds(event.target.value),
              })
            }
          />
        </label>
        <p className="ff-join-inspector__hint">
          Overall timeout is a hard stop and wins over per-branch timers.
        </p>
      </section>
    </aside>
  )
}
