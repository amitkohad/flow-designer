/** Insert Node catalog for edge `+` popover (C2 / US2). */

export type InsertableNodeType =
  | 'HTTP'
  | 'Notify'
  | 'HumanApproval'
  | 'Split'
  | 'Merge'
  | 'Wait'

export type InsertCatalogItem = {
  type: InsertableNodeType
  title: string
  description: string
  /** Short glyph / initial shown in the catalog icon tile */
  icon: string
  /** Default card title when spliced onto an edge */
  defaultLabel: string
  defaultSubtitle: string
  /** Optional seed config for draft/IR placeholders */
  defaultData?: Record<string, unknown>
}

/** Ordered catalog: HTTP, Notify, Human approval, Split, Merge, Wait. */
export const INSERT_CATALOG: InsertCatalogItem[] = [
  {
    type: 'HTTP',
    title: 'HTTP',
    description: 'Call an external API via HTTP Activity',
    icon: 'H',
    defaultLabel: 'HTTP request',
    defaultSubtitle: 'Execute HTTP Activity',
    defaultData: {
      method: 'GET',
      url: '',
      retry_preset: 'default',
      use_connector_secret: false,
    },
  },
  {
    type: 'Notify',
    title: 'Notify',
    description: 'Send email or Slack via notify Activity',
    icon: 'N',
    defaultLabel: 'Notify',
    defaultSubtitle: 'Email or Slack notification',
    defaultData: {
      channel: 'slack',
      message: '',
      to: '',
      subject: 'Flowforge notification',
      retry_preset: 'default',
      use_connector_secret: true,
    },
  },
  {
    type: 'HumanApproval',
    title: 'Human approval',
    description: 'Pause for an assignee decision before continuing',
    icon: 'A',
    defaultLabel: 'Approve',
    defaultSubtitle: 'Await human decision',
  },
  {
    type: 'Split',
    title: 'Split',
    description: 'Fan out into parallel PATH branches',
    icon: 'S',
    defaultLabel: 'Split',
    defaultSubtitle: 'Fan-out parallel branches',
  },
  {
    type: 'Merge',
    title: 'Merge',
    description: 'Join parallel branches with a join policy',
    icon: 'M',
    defaultLabel: 'Merge',
    defaultSubtitle: 'Merges 0 branches together',
  },
  {
    type: 'Wait',
    title: 'Wait',
    description: 'Delay with a Workflow timer',
    icon: 'W',
    defaultLabel: 'Wait',
    defaultSubtitle: 'Delay with Workflow timer',
    defaultData: { duration_seconds: 60 },
  },
]

export function catalogItemFor(
  type: InsertableNodeType,
): InsertCatalogItem | undefined {
  return INSERT_CATALOG.find((item) => item.type === type)
}
