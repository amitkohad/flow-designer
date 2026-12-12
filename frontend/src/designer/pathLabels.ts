/** Default Split branch path pills (C3 / US3). */

export const SPLIT_PATH_LABELS = ['PATH A', 'PATH B', 'PATH C'] as const

export type SplitPathLabel = (typeof SPLIT_PATH_LABELS)[number]

export function isSplitPathLabel(value: unknown): value is SplitPathLabel {
  return (
    typeof value === 'string' &&
    (SPLIT_PATH_LABELS as readonly string[]).includes(value)
  )
}
