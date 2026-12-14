/** Display metadata for IR node types (B2 linear + canvas placeholders). */

export type IrNodeType =
  | 'Manual'
  | 'HTTP'
  | 'Notify'
  | 'Wait'
  | 'End'
  | 'Split'
  | 'Merge'
  | 'HumanApproval'

export type BadgeTone = {
  label: string
  background: string
  color: string
  dot: string
}

export const NODE_BADGES: Record<string, BadgeTone> = {
  Manual: {
    label: 'TRIGGER',
    background: '#ececef',
    color: '#6b7280',
    dot: '#6b7280',
  },
  HTTP: {
    label: 'HTTP',
    background: '#e8eef2',
    color: '#3a5f7a',
    dot: '#3a5f7a',
  },
  Notify: {
    label: 'NOTIFY',
    background: '#e8f0e6',
    color: '#3d5a3a',
    dot: '#3d5a3a',
  },
  Wait: {
    label: 'WAIT',
    background: '#eef2e8',
    color: '#4a6741',
    dot: '#4a6741',
  },
  End: {
    label: 'END',
    background: '#ececef',
    color: '#6b7280',
    dot: '#6b7280',
  },
  Split: {
    label: 'SPLIT',
    background: '#ece8f4',
    color: '#5b4a7a',
    dot: '#5b4a7a',
  },
  Merge: {
    label: 'MERGE',
    background: '#f5e8ee',
    color: '#8a3f5c',
    dot: '#c96b8c',
  },
  HumanApproval: {
    label: 'APPROVAL',
    background: '#f3ebe2',
    color: '#8a5a2b',
    dot: '#b5672d',
  },
}

export const DEFAULT_SUBTITLES: Record<string, string> = {
  Manual: 'Trigger from UI or API',
  HTTP: 'Execute HTTP Activity',
  Notify: 'Email or Slack notification',
  Wait: 'Delay with Workflow timer',
  End: 'Terminal step',
  Split: 'Fan-out parallel branches',
  Merge: 'Merges 0 branches together',
  HumanApproval: 'Await human decision',
}

export function badgeForType(type: string): BadgeTone {
  return (
    NODE_BADGES[type] ?? {
      label: type.toUpperCase(),
      background: '#ececef',
      color: '#6b7280',
      dot: '#6b7280',
    }
  )
}

export function defaultSubtitle(type: string): string {
  return DEFAULT_SUBTITLES[type] ?? type
}
