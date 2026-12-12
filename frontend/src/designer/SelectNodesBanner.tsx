import './SelectNodesBanner.css'

type SelectNodesBannerProps = {
  open: boolean
  onCancel: () => void
}

export function SelectNodesBanner({ open, onCancel }: SelectNodesBannerProps) {
  if (!open) return null

  return (
    <div className="ff-select-banner-wrap" data-testid="select-nodes-banner">
      <div className="ff-select-banner" role="status">
        <p className="ff-select-banner__text">Pick a Node to Route to…</p>
        <button
          type="button"
          className="ff-select-banner__close"
          aria-label="Stop selecting nodes"
          data-testid="select-nodes-banner-close"
          onClick={onCancel}
        >
          ×
        </button>
      </div>
      <p className="ff-select-banner__hint">
        Canvas dimmed · ineligible nodes greyed · click an eligible branch node
        to merge
      </p>
    </div>
  )
}
