/**
 * What a signed-in person is, and what that lets them see.
 *
 * Navigation is derived from permissions rather than from a role name. The
 * depot's own rule — an administrator sees everything but is not a pharmacist,
 * so ordering medicines is not theirs to do — then enforces itself twice: the
 * ordering screens live in the portal realm, which needs a separate login, and
 * no permission an administrator holds reveals them here.
 */

export type Session = {
  id: string;
  tenantId: string;
  email: string;
  firstName: string;
  lastName: string;
  permissions: readonly string[];
};

export type NavItem = {
  /** Translation key, also the nav's identity. */
  key: string;
  path: string;
  /** The permission that reveals this screen. */
  permission: string;
  /** Masthead copy, so the rail, the guard and the heading cannot drift. */
  title: string;
  subtitle: string;
};

export type NavGroup = {
  section: string;
  items: readonly NavItem[];
};

/**
 * Every screen that exists, with the permission that reveals it.
 *
 * Screens still to be built are absent rather than present and inert: a rail
 * full of links that go nowhere teaches people to stop trusting the rail.
 */
export const NAV: readonly NavGroup[] = [
  {
    section: 'nav.section_operations',
    items: [
      {
        key: 'nav.receiving',
        path: '/receiving',
        permission: 'quality.read',
        title: 'receiving.title',
        subtitle: 'receiving.subtitle',
      },
      {
        key: 'nav.warehouse',
        path: '/warehouse',
        permission: 'inventory.manage',
        title: 'warehouse.title',
        subtitle: 'warehouse.subtitle',
      },
      {
        key: 'nav.actions',
        path: '/actions',
        permission: 'actions.read',
        title: 'actions.title',
        subtitle: 'actions.subtitle',
      },
      {
        key: 'nav.quality',
        path: '/quality',
        permission: 'quality.release',
        title: 'quality.review_title',
        subtitle: 'quality.review_subtitle',
      },
      {
        key: 'nav.near_expiry',
        path: '/near-expiry',
        permission: 'inventory.read',
        title: 'stock.near_expiry_title',
        subtitle: 'stock.near_expiry_subtitle',
      },
      {
        key: 'nav.reorder',
        path: '/reorder',
        permission: 'inventory.read',
        title: 'stock.reorder_title',
        subtitle: 'stock.reorder_subtitle',
      },
      {
        key: 'nav.destructions',
        path: '/destructions',
        permission: 'inventory.read',
        title: 'destruction.title',
        subtitle: 'destruction.subtitle',
      },
      {
        key: 'nav.documents',
        path: '/documents',
        permission: 'tenant.read',
        title: 'documents.title',
        subtitle: 'documents.subtitle',
      },
      {
        key: 'nav.products',
        path: '/products',
        permission: 'products.read',
        title: 'products.page_title',
        subtitle: 'products.page_subtitle',
      },
      {
        key: 'nav.imports',
        path: '/imports',
        // The rail takes one permission. Reading the catalogue is the widest
        // of the three; the screen then shows only the kinds this person may
        // read, and the upload button only where they may load.
        permission: 'products.read',
        title: 'imports.title',
        subtitle: 'imports.subtitle',
      },
    ],
  },
  {
    section: 'nav.section_commerce',
    items: [
      {
        key: 'nav.orders',
        path: '/orders',
        // Reading orders is not enough: every button on this screen moves
        // stock or money.
        permission: 'orders.manage',
        title: 'desk.title',
        subtitle: 'desk.subtitle',
      },
      {
        key: 'nav.pharmacies',
        path: '/pharmacies',
        permission: 'pharmacies.read',
        title: 'parties.pharmacies_page_title',
        subtitle: 'parties.pharmacies_page_subtitle',
      },
      {
        key: 'nav.suppliers',
        path: '/suppliers',
        permission: 'suppliers.read',
        title: 'parties.suppliers_page_title',
        subtitle: 'parties.suppliers_page_subtitle',
      },
      {
        key: 'nav.purchase_orders',
        path: '/purchase-orders',
        permission: 'purchasing.read',
        title: 'purchasing.title',
        subtitle: 'purchasing.subtitle',
      },
      {
        key: 'nav.pricing',
        path: '/pricing',
        permission: 'pricing.read',
        title: 'pricing.title',
        subtitle: 'pricing.subtitle',
      },
      {
        key: 'nav.accounting',
        path: '/accounting',
        permission: 'purchasing.read',
        title: 'accounting.title',
        subtitle: 'accounting.subtitle',
      },
      {
        key: 'nav.payments',
        path: '/payments',
        // The list of balances is read with receivables.read; every role
        // that records payments has both.
        permission: 'payments.read',
        title: 'payments.title',
        subtitle: 'payments.subtitle',
      },
      {
        key: 'nav.owner',
        path: '/owner',
        permission: 'intelligence.read',
        title: 'owner.title',
        subtitle: 'owner.subtitle',
      },
    ],
  },
  {
    section: 'nav.section_admin',
    items: [
      {
        key: 'nav.company',
        path: '/settings/company',
        permission: 'tenant.read',
        title: 'admin.company_title',
        subtitle: 'admin.company_subtitle',
      },
      {
        key: 'nav.users',
        path: '/settings/users',
        permission: 'users.read',
        title: 'admin.users_page_title',
        subtitle: 'admin.users_page_subtitle',
      },
      {
        key: 'nav.roles',
        path: '/settings/roles',
        permission: 'roles.read',
        title: 'admin.roles_page_title',
        subtitle: 'admin.roles_page_subtitle',
      },
      {
        key: 'nav.depots',
        path: '/settings/depots',
        permission: 'warehouses.read',
        title: 'depots.page_title',
        subtitle: 'depots.page_subtitle',
      },
      {
        key: 'nav.audit',
        path: '/settings/audit',
        permission: 'audit.read',
        title: 'audit.page_title',
        subtitle: 'audit.page_subtitle',
      },
    ],
  },
];

/** Every screen, flat. The rail groups them; the router does not care. */
export const SCREENS: readonly NavItem[] = NAV.flatMap((group) => group.items);

/** The screen a path belongs to, its own pages (a product's, say) included. */
export function screenAt(path: string): NavItem | undefined {
  return (
    SCREENS.find((item) => item.path === path) ??
    SCREENS.find((item) => path.startsWith(`${item.path}/`))
  );
}

export function can(session: Session | null, permission: string): boolean {
  return session ? session.permissions.includes(permission) : false;
}

export function canAny(session: Session | null, permissions: readonly string[]): boolean {
  return permissions.some((permission) => can(session, permission));
}

/** The rail this person sees. Groups left empty by their permissions drop out. */
export function visibleNav(session: Session | null): NavGroup[] {
  return NAV.map((group) => ({
    section: group.section,
    items: group.items.filter((item) => can(session, item.permission)),
  })).filter((group) => group.items.length > 0);
}

/** Every path this person may open, for guarding routes. */
export function permittedPaths(session: Session | null): string[] {
  return SCREENS.filter((item) => can(session, item.permission)).map((item) => item.path);
}

export function permissionForPath(path: string): string | undefined {
  return screenAt(path)?.permission;
}

/**
 * Where to land after signing in: the first screen this person can open.
 *
 * `null` means an account with no screens at all — a real state, not an error
 * to swallow, so the caller says so rather than showing an empty shell.
 */
export function landingFor(session: Session | null): string | null {
  return permittedPaths(session)[0] ?? null;
}

/**
 * Which action queue this person works out of.
 *
 * Mirrors ROLE_NOTIFICATION_PERMISSION on the server, which decides who an
 * action is raised against. Ordered widest first, so somebody holding several
 * of these — an administrator holds them all — reads as the overseeing role
 * rather than as whichever happened to be checked first.
 */
const ROLE_PERMISSION: readonly (readonly [string, string])[] = [
  ['owner', 'audit.read'],
  ['quality_pharmacist', 'quality.read'],
  ['comptable', 'finance.receivables.read'],
  ['order_desk', 'orders.read'],
  ['warehouse', 'inventory.read'],
];

export type WorkRole =
  'owner' | 'quality_pharmacist' | 'comptable' | 'order_desk' | 'warehouse' | 'auditor';

export function primaryRole(session: Session | null): WorkRole {
  for (const [role, permission] of ROLE_PERMISSION) {
    if (can(session, permission)) return role as WorkRole;
  }
  // Holds none of the queue permissions: can read actions but not own them.
  return 'auditor';
}

/** Initials for the rail. Falls back to the email when a name is missing. */
export function initials(session: Session): string {
  const letters = [session.firstName, session.lastName]
    .map((part) => part.trim()[0])
    .filter(Boolean)
    .join('');
  return (letters || session.email.trim()[0] || '?').toUpperCase();
}

export function fullName(session: Session): string {
  return (
    [session.firstName, session.lastName]
      .map((part) => part.trim())
      .filter(Boolean)
      .join(' ') || session.email
  );
}

/** The shape `/auth/me` and `/auth/login` both return. */
type AuthenticatedUserRead = {
  id: string;
  tenant_id: string;
  email: string;
  first_name: string;
  last_name: string;
  is_active: boolean;
  permissions?: string[] | null;
  csrf_token?: string | null;
};

export function toSession(payload: AuthenticatedUserRead): Session {
  return {
    id: payload.id,
    tenantId: payload.tenant_id,
    email: payload.email,
    firstName: payload.first_name,
    lastName: payload.last_name,
    permissions: payload.permissions ?? [],
  };
}
