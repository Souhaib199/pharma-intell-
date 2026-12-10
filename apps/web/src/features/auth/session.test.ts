import { describe, expect, it } from 'vitest';

import {
  NAV,
  can,
  canAny,
  fullName,
  initials,
  landingFor,
  permissionForPath,
  permittedPaths,
  toSession,
  visibleNav,
  type Session,
} from './session';

function session(permissions: string[]): Session {
  return {
    id: 'u1',
    tenantId: 't1',
    email: 'karim@atpharm.dz',
    firstName: 'Karim',
    lastName: 'Belkacem',
    permissions,
  };
}

describe('permission checks', () => {
  it('refuses everything when nobody is signed in', () => {
    expect(can(null, 'quality.read')).toBe(false);
    expect(canAny(null, ['quality.read', 'actions.read'])).toBe(false);
    expect(visibleNav(null)).toEqual([]);
    expect(landingFor(null)).toBeNull();
  });

  it('grants only what is held', () => {
    const user = session(['quality.read']);
    expect(can(user, 'quality.read')).toBe(true);
    expect(can(user, 'quality.release')).toBe(false);
  });
});

describe('navigation derived from permissions', () => {
  it('drops a group whose every item is withheld', () => {
    const warehouseOnly = session(['inventory.manage']);
    const groups = visibleNav(warehouseOnly);

    expect(groups).toHaveLength(1);
    expect(groups[0].section).toBe('nav.section_operations');
    expect(groups[0].items.map((item) => item.key)).toEqual(['nav.warehouse']);
  });

  it('shows the whole rail to an account that holds every permission', () => {
    const everything = session(NAV.flatMap((g) => g.items).map((item) => item.permission));
    expect(visibleNav(everything)).toHaveLength(NAV.length);
  });

  it('keeps receiving and release apart', () => {
    // Seeing what arrived is not the same authority as putting it on sale.
    const receiver = session(['quality.read']);
    expect(permittedPaths(receiver)).toEqual(['/receiving']);
    expect(permittedPaths(session(['quality.release']))).toEqual(['/quality']);
  });

  it('lands a person on their first available screen', () => {
    expect(landingFor(session(['intelligence.read']))).toBe('/owner');
    expect(landingFor(session(['actions.read', 'pricing.read']))).toBe('/actions');
  });

  it('maps every nav path back to the permission that guards it', () => {
    for (const item of NAV.flatMap((group) => group.items)) {
      expect(permissionForPath(item.path)).toBe(item.permission);
    }
    expect(permissionForPath('/nowhere')).toBeUndefined();
  });

  it('gives every nav item a unique key and path', () => {
    const items = NAV.flatMap((group) => group.items);
    expect(new Set(items.map((item) => item.key)).size).toBe(items.length);
    expect(new Set(items.map((item) => item.path)).size).toBe(items.length);
  });
});

describe('reading the server payload', () => {
  it('treats a missing permission list as no permissions, not as a crash', () => {
    const parsed = toSession({
      id: 'u1',
      tenant_id: 't1',
      email: 'karim@atpharm.dz',
      first_name: 'Karim',
      last_name: 'Belkacem',
      is_active: true,
      permissions: null,
    });

    expect(parsed.permissions).toEqual([]);
    expect(landingFor(parsed)).toBeNull();
  });

  it('carries the permissions the server sent', () => {
    const parsed = toSession({
      id: 'u1',
      tenant_id: 't1',
      email: 'karim@atpharm.dz',
      first_name: 'Karim',
      last_name: 'Belkacem',
      is_active: true,
      permissions: ['actions.read'],
    });

    expect(can(parsed, 'actions.read')).toBe(true);
  });
});

describe('how a person is labelled', () => {
  it('builds initials from the name', () => {
    expect(initials(session([]))).toBe('KB');
    expect(fullName(session([]))).toBe('Karim Belkacem');
  });

  it('falls back to the email when the name is blank', () => {
    const nameless = { ...session([]), firstName: '', lastName: '' };
    expect(initials(nameless)).toBe('K');
    expect(fullName(nameless)).toBe('karim@atpharm.dz');
  });
});
