import type { TFunction } from 'i18next';
import { describe, expect, it } from 'vitest';

import { actionLabel, auditQuery, metadataEntries } from './audit-data';
import {
  type ApiDepot,
  type ApiLocation,
  EMPTY_DEPOT,
  EMPTY_LOCATION,
  codeValid,
  depotCreateBody,
  depotDraft,
  depotPatch,
  locationCreateBody,
  locationDraft,
  locationPatch,
  orderDepots,
} from './depot-data';

/** The browser's share of the depots and audit screens; the rules live on the server. */

const depot: ApiDepot = {
  id: 'd1',
  warehouse_code: 'ALG-01',
  name: 'Dépôt Alger',
  status: 'active',
  country_code: 'DZ',
  region_code: null,
  city: 'Alger',
  address: null,
  location_count: 0,
};

const location: ApiLocation = {
  id: 'l1',
  warehouse_id: 'd1',
  location_code: 'A-01',
  name: 'Rayon A',
  location_type: 'storage',
  temperature_class: 'ambient',
  secure: false,
  status: 'active',
};

describe('depots', () => {
  it('accepts the codes the server accepts', () => {
    expect(codeValid('ALG-01')).toBe(true);
    expect(codeValid('AB')).toBe(false);
    expect(codeValid('ALG 01')).toBe(false);
    expect(codeValid('X'.repeat(33))).toBe(false);
  });

  it('builds a new depot with the code in capitals and empty fields as null', () => {
    expect(depotCreateBody({ ...EMPTY_DEPOT, code: ' alg-02 ', name: ' Oran ' })).toEqual({
      warehouse_code: 'ALG-02',
      name: 'Oran',
      country_code: 'DZ',
      region_code: null,
      city: null,
      address: null,
    });
    expect(depotCreateBody({ ...EMPTY_DEPOT, code: 'ALG-02' })).toBeNull();
  });

  it('sends only what changed, and an emptied field as null', () => {
    expect(depotPatch(depot, depotDraft(depot))).toBeNull();
    expect(depotPatch(depot, { ...depotDraft(depot), city: '', address: 'Rue 1' })).toEqual({
      city: null,
      address: 'Rue 1',
    });
    expect(depotPatch(depot, { ...depotDraft(depot), name: ' ' })).toBeNull();
  });

  it('lists working depots first, then by code', () => {
    const ordered = orderDepots([
      { ...depot, id: 'b', warehouse_code: 'B', status: 'active' },
      { ...depot, id: 'a', warehouse_code: 'A', status: 'inactive' },
      { ...depot, id: 'c', warehouse_code: 'C', status: 'active' },
    ]);
    expect(ordered.map((d) => d.id)).toEqual(['b', 'c', 'a']);
  });
});

describe('locations', () => {
  it('builds a new location', () => {
    expect(
      locationCreateBody({ ...EMPTY_LOCATION, code: 'cf-1', name: 'Froid', type: 'cold_room' }),
    ).toEqual({
      location_code: 'CF-1',
      name: 'Froid',
      location_type: 'cold_room',
      temperature_class: 'ambient',
      secure: false,
    });
  });

  it('sends only what changed', () => {
    expect(locationPatch(location, locationDraft(location))).toBeNull();
    expect(
      locationPatch(location, { ...locationDraft(location), secure: true, temperature: 'frozen' }),
    ).toEqual({ secure: true, temperature_class: 'frozen' });
  });
});

describe('audit', () => {
  it('counts the whole of the last day', () => {
    const query = auditQuery({ actor: 'u1', from: '2026-12-01', to: '2026-12-01' }, 2, 50);
    expect(query.actor_user_id).toBe('u1');
    expect(query.page).toBe(2);
    const from = new Date(String(query.occurred_from));
    const to = new Date(String(query.occurred_to));
    expect(to.getTime() - from.getTime()).toBe(24 * 60 * 60 * 1000);
  });

  it('leaves out filters that are not set', () => {
    expect(auditQuery({ actor: '', from: '', to: '' }, 1, 50)).toEqual({ page: 1, page_size: 50 });
  });

  it('names an event, or shows its code when it has no name', () => {
    const t = ((key: string) =>
      ({ 'audit.subject_warehouse': 'Depot', 'audit.verb_created': 'created' })[key] ??
      '') as TFunction;
    expect(actionLabel('warehouse.created', t)).toBe('Depot · created');
    expect(actionLabel('patient.created', t)).toBe('patient.created');
  });

  it('orders the recorded details', () => {
    expect(metadataEntries({ role_id: 'r', permission_code: 'p' })).toEqual([
      ['permission_code', 'p'],
      ['role_id', 'r'],
    ]);
  });
});
