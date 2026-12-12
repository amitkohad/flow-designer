import { useEffect, useRef } from 'react'
import {
  INSERT_CATALOG,
  type InsertableNodeType,
} from './insertCatalog'
import { badgeForType } from './nodeMeta'
import './InsertNodePopover.css'

export type InsertNodePopoverProps = {
  open: boolean
  anchor: { x: number; y: number } | null
  onClose: () => void
  onSelect: (type: InsertableNodeType) => void
}

export function InsertNodePopover({
  open,
  anchor,
  onClose,
  onSelect,
}: InsertNodePopoverProps) {
  const panelRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (!open) return

    function onKey(event: KeyboardEvent) {
      if (event.key === 'Escape') onClose()
    }
    function onPointer(event: MouseEvent) {
      const target = event.target as Node | null
      if (panelRef.current && target && !panelRef.current.contains(target)) {
        onClose()
      }
    }
    document.addEventListener('keydown', onKey)
    document.addEventListener('mousedown', onPointer)
    return () => {
      document.removeEventListener('keydown', onKey)
      document.removeEventListener('mousedown', onPointer)
    }
  }, [open, onClose])

  if (!open || !anchor) return null

  // Keep the panel on-screen for typical designer viewports.
  const left = Math.min(anchor.x + 12, window.innerWidth - 300)
  const top = Math.min(anchor.y + 12, window.innerHeight - 360)

  return (
    <div
      ref={panelRef}
      className="ff-insert-popover"
      role="dialog"
      aria-label="Insert node"
      data-testid="insert-node-popover"
      style={{ left, top }}
    >
      <header className="ff-insert-popover__header">
        <h2 className="ff-insert-popover__title">Insert node</h2>
        <button
          type="button"
          className="ff-insert-popover__close"
          aria-label="Close insert node popover"
          data-testid="insert-node-close"
          onClick={onClose}
        >
          ×
        </button>
      </header>
      <ul className="ff-insert-popover__list" role="listbox" aria-label="Node types">
        {INSERT_CATALOG.map((item) => {
          const badge = badgeForType(item.type)
          return (
            <li key={item.type}>
              <button
                type="button"
                className="ff-insert-popover__item"
                role="option"
                data-testid={`insert-catalog-${item.type}`}
                aria-label={`Insert ${item.title}`}
                onClick={() => onSelect(item.type)}
              >
                <span
                  className="ff-insert-popover__icon"
                  style={{ background: badge.background, color: badge.color }}
                  aria-hidden
                >
                  {item.icon}
                </span>
                <span className="ff-insert-popover__copy">
                  <span className="ff-insert-popover__item-title">{item.title}</span>
                  <span className="ff-insert-popover__item-desc">
                    {item.description}
                  </span>
                </span>
              </button>
            </li>
          )
        })}
      </ul>
    </div>
  )
}
