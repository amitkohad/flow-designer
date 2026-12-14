/** Product RBAC v0 headers for the BFF (I1). Not Temporal Cloud auth. */

export type ProductRole = 'editor' | 'publisher' | 'operator' | 'approver'

/** SPA default: builder without Approver — Approvals Submit shows Forbidden. */
export const DEFAULT_ROLES: ProductRole[] = ['editor', 'publisher', 'operator']

export const DEFAULT_USER_ID = 'priya-shah'

const ROLES_KEY = 'flowforge.roles'
const USER_KEY = 'flowforge.user'

function parseRoles(raw: string | null | undefined): ProductRole[] | null {
  if (!raw?.trim()) return null
  const allowed = new Set<ProductRole>([
    'editor',
    'publisher',
    'operator',
    'approver',
  ])
  const roles = raw
    .split(',')
    .map((p) => p.trim().toLowerCase())
    .filter((p): p is ProductRole => allowed.has(p as ProductRole))
  return roles.length ? roles : null
}

export function getAuthHeaders(): Record<string, string> {
  const fromEnv = parseRoles(import.meta.env.VITE_FLOWFORGE_ROLES as string | undefined)
  const fromStorage =
    typeof localStorage !== 'undefined'
      ? parseRoles(localStorage.getItem(ROLES_KEY))
      : null
  const roles = fromStorage ?? fromEnv ?? DEFAULT_ROLES
  const user =
    (typeof localStorage !== 'undefined' && localStorage.getItem(USER_KEY)) ||
    (import.meta.env.VITE_FLOWFORGE_USER as string | undefined) ||
    DEFAULT_USER_ID

  return {
    'X-Flowforge-User': user,
    'X-Flowforge-Roles': roles.join(','),
  }
}

export function setDemoRoles(roles: ProductRole[]): void {
  if (typeof localStorage === 'undefined') return
  localStorage.setItem(ROLES_KEY, roles.join(','))
}
