/** JoinPolicy shape persisted on Merge node data (IR / C5). */

export type JoinMode = 'wait_all' | 'wait_any' | 'n_of_m'

export type JoinPolicy = {
  mode: JoinMode
  n_of_m: number | null
  fail_fast: boolean
  ignore_failures: boolean
  per_branch_timeout_seconds: number | null
  overall_timeout_seconds: number | null
}

export const DEFAULT_JOIN_POLICY: JoinPolicy = {
  mode: 'wait_all',
  n_of_m: null,
  fail_fast: false,
  ignore_failures: false,
  per_branch_timeout_seconds: null,
  overall_timeout_seconds: null,
}

export const JOIN_MODE_OPTIONS: {
  value: JoinMode
  label: string
  description: string
}[] = [
  {
    value: 'wait_all',
    label: 'Wait all',
    description: 'Barrier — all branches complete',
  },
  {
    value: 'wait_any',
    label: 'Wait any',
    description: 'Continue on first success',
  },
  {
    value: 'n_of_m',
    label: 'N of M',
    description: 'Continue when N of M complete',
  },
]

export function normalizeJoinPolicy(raw: unknown): JoinPolicy {
  if (!raw || typeof raw !== 'object') return { ...DEFAULT_JOIN_POLICY }
  const obj = raw as Record<string, unknown>
  const modeRaw = obj.mode
  const mode: JoinMode =
    modeRaw === 'wait_any' || modeRaw === 'n_of_m' || modeRaw === 'wait_all'
      ? modeRaw
      : 'wait_all'

  return {
    mode,
    n_of_m: asOptionalInt(obj.n_of_m ?? obj.nOfM),
    fail_fast: asBool(obj.fail_fast ?? obj.failFast),
    ignore_failures: asBool(obj.ignore_failures ?? obj.ignoreFailures),
    per_branch_timeout_seconds: asOptionalPositiveNumber(
      obj.per_branch_timeout_seconds ?? obj.perBranchTimeoutSeconds,
    ),
    overall_timeout_seconds: asOptionalPositiveNumber(
      obj.overall_timeout_seconds ?? obj.overallTimeoutSeconds,
    ),
  }
}

function asBool(value: unknown): boolean {
  if (typeof value === 'boolean') return value
  if (typeof value === 'number') return value !== 0
  if (typeof value === 'string') {
    return ['1', 'true', 'yes', 'on'].includes(value.trim().toLowerCase())
  }
  return false
}

function asOptionalInt(value: unknown): number | null {
  if (value == null || value === '') return null
  const n = Number(value)
  if (!Number.isFinite(n)) return null
  return Math.trunc(n)
}

function asOptionalPositiveNumber(value: unknown): number | null {
  if (value == null || value === '') return null
  const n = Number(value)
  if (!Number.isFinite(n) || n <= 0) return null
  return n
}

/** Seconds ↔ minutes helpers for inspector inputs. */
export function secondsToMinutes(seconds: number | null): string {
  if (seconds == null) return ''
  return String(seconds / 60)
}

export function minutesToSeconds(minutesText: string): number | null {
  const trimmed = minutesText.trim()
  if (!trimmed) return null
  const minutes = Number(trimmed)
  if (!Number.isFinite(minutes) || minutes <= 0) return null
  return minutes * 60
}
