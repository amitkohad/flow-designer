/** PATH A/B/C BranchEdge pill used on Split fan-out edges (C3 / US3). */

type EdgePathPillProps = {
  label: string
}

export function EdgePathPill({ label }: EdgePathPillProps) {
  return (
    <span
      className="ff-edge-path-pill"
      data-testid="edge-path-pill"
      aria-label={label}
    >
      {label}
    </span>
  )
}
