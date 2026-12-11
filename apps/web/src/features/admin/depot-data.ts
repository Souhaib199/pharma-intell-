/**
 * Depots and the storage locations inside them: what the browser sends and
 * how it orders what it shows. The rules (unique codes, what a location may
 * hold) live on the server.
 */

export type DepotStatus = 'active' | 'inactive';

export type ApiDepot = {
  id: string;
  warehouse_code: string;
  name: string;
  status: DepotStatus;
  country_code: string;
  region_code: string | null;
  city: string | null;
  address: string | null;
  location_count: number;
};

export type DepotDraft = {
  code: string;
  name: string;
  region: string;
  city: string;
  address: string;
};

export const EMPTY_DEPOT: DepotDraft = { code: '', name: '', region: '', city: '', address: '' };

/** The server's rule for a code: 3 to 32 letters, digits or hyphens. */
export function codeValid(code: string, max = 32): boolean {
  const value = code.trim();
  return value.length >= 3 && value.length <= max && /^[\p{L}\p{N}-]+$/u.test(value);
}

const optional = (value: string): string | null => (value.trim() === '' ? null : value.trim());

export function depotCreateBody(draft: DepotDraft) {
  if (!codeValid(draft.code) || !draft.name.trim()) return null;
  return {
    warehouse_code: draft.code.trim().toUpperCase(),
    name: draft.name.trim(),
    country_code: 'DZ',
    region_code: optional(draft.region),
    city: optional(draft.city),
    address: optional(draft.address),
  };
}

export function depotDraft(depot: ApiDepot): DepotDraft {
  return {
    code: depot.warehouse_code,
    name: depot.name,
    region: depot.region_code ?? '',
    city: depot.city ?? '',
    address: depot.address ?? '',
  };
}

/** Only the fields that changed; an emptied field is sent as null to clear it. */
export function depotPatch(
  depot: ApiDepot,
  draft: DepotDraft,
): Record<string, string | null> | null {
  if (!draft.name.trim()) return null;
  const next = {
    name: draft.name.trim(),
    region_code: optional(draft.region),
    city: optional(draft.city),
    address: optional(draft.address),
  };
  const patch: Record<string, string | null> = {};
  for (const [field, value] of Object.entries(next)) {
    if (depot[field as keyof ApiDepot] !== value) patch[field] = value;
  }
  return Object.keys(patch).length > 0 ? patch : null;
}

/** Working depots first, then by code, so the list reads the same every day. */
export function orderDepots(depots: readonly ApiDepot[]): ApiDepot[] {
  return [...depots].sort(
    (a, b) =>
      Number(a.status !== 'active') - Number(b.status !== 'active') ||
      a.warehouse_code.localeCompare(b.warehouse_code),
  );
}

/* --------------------------------------------------------------- locations */

export const LOCATION_TYPES = ['storage', 'cold_room', 'quarantine', 'returns', 'staging'] as const;
export const TEMPERATURE_CLASSES = ['ambient', 'refrigerated', 'frozen'] as const;

export type LocationType = (typeof LOCATION_TYPES)[number];
export type TemperatureClass = (typeof TEMPERATURE_CLASSES)[number];

export type ApiLocation = {
  id: string;
  warehouse_id: string;
  location_code: string;
  name: string;
  location_type: LocationType;
  temperature_class: TemperatureClass;
  secure: boolean;
  status: DepotStatus;
};

export type LocationDraft = {
  code: string;
  name: string;
  type: LocationType;
  temperature: TemperatureClass;
  secure: boolean;
};

export const EMPTY_LOCATION: LocationDraft = {
  code: '',
  name: '',
  type: 'storage',
  temperature: 'ambient',
  secure: false,
};

export function locationCreateBody(draft: LocationDraft) {
  if (!codeValid(draft.code) || !draft.name.trim()) return null;
  return {
    location_code: draft.code.trim().toUpperCase(),
    name: draft.name.trim(),
    location_type: draft.type,
    temperature_class: draft.temperature,
    secure: draft.secure,
  };
}

export function locationDraft(location: ApiLocation): LocationDraft {
  return {
    code: location.location_code,
    name: location.name,
    type: location.location_type,
    temperature: location.temperature_class,
    secure: location.secure,
  };
}

export function locationPatch(
  location: ApiLocation,
  draft: LocationDraft,
): Record<string, string | boolean> | null {
  if (!draft.name.trim()) return null;
  const patch: Record<string, string | boolean> = {};
  if (draft.name.trim() !== location.name) patch.name = draft.name.trim();
  if (draft.type !== location.location_type) patch.location_type = draft.type;
  if (draft.temperature !== location.temperature_class) patch.temperature_class = draft.temperature;
  if (draft.secure !== location.secure) patch.secure = draft.secure;
  return Object.keys(patch).length > 0 ? patch : null;
}

export function orderLocations(locations: readonly ApiLocation[]): ApiLocation[] {
  return [...locations].sort(
    (a, b) =>
      Number(a.status !== 'active') - Number(b.status !== 'active') ||
      a.location_code.localeCompare(b.location_code),
  );
}
