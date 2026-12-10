import type {
  Location,
  LocationPurpose,
  ScannedBatch,
  StorageClass,
  TemperatureClass,
} from './putaway-data';

/** The put-away queue, in the shape the server sends it. */
export type ApiPutAwayQueue = {
  items: {
    batch_id: string;
    product_id: string;
    product_code: string;
    product_name: string;
    storage_class: string;
    batch_number: string;
    expiry_date: string;
    quality_status: string;
    quantity: number;
    from_location_id: string;
    from_location_code: string;
    from_location_name: string;
    suitable_location_ids: string[];
  }[];
  locations: {
    id: string;
    location_code: string;
    name: string;
    location_type: string;
    temperature_class: string;
    secure: boolean;
    status: string;
  }[];
};

const PURPOSES: LocationPurpose[] = ['storage', 'cold_room', 'quarantine', 'staging', 'returns'];
const TEMPERATURES: TemperatureClass[] = ['ambient', 'refrigerated', 'frozen'];
const STORAGE_CLASSES: StorageClass[] = ['ambient', 'refrigerated', 'frozen', 'controlled'];

function oneOf<T extends string>(allowed: T[], value: string, fallback: T): T {
  return (allowed as string[]).includes(value) ? (value as T) : fallback;
}

export function toLocation(raw: ApiPutAwayQueue['locations'][number]): Location {
  return {
    id: raw.id,
    code: raw.location_code,
    name: raw.name,
    purpose: oneOf(PURPOSES, raw.location_type, 'storage'),
    temperature: oneOf(TEMPERATURES, raw.temperature_class, 'ambient'),
    secure: raw.secure,
  };
}

export function toScannedBatch(
  raw: ApiPutAwayQueue['items'][number],
  locations: Map<string, Location>,
): ScannedBatch {
  const from = locations.get(raw.from_location_id) ?? {
    id: raw.from_location_id,
    code: raw.from_location_code,
    name: raw.from_location_name,
    purpose: 'staging' as const,
    temperature: 'ambient' as const,
    secure: false,
  };

  return {
    batchId: raw.batch_id,
    batchNumber: raw.batch_number,
    productName: raw.product_name,
    productCode: raw.product_code,
    storageClass: oneOf(STORAGE_CLASSES, raw.storage_class, 'ambient'),
    quantity: raw.quantity,
    expiryDate: raw.expiry_date,
    released: raw.quality_status === 'released',
    fromLocation: from,
    suitableLocationIds: raw.suitable_location_ids,
  };
}

export function toQueue(raw: ApiPutAwayQueue): {
  batches: ScannedBatch[];
  locations: Location[];
} {
  const locations = raw.locations.map(toLocation);
  const byId = new Map(locations.map((location) => [location.id, location]));
  return { batches: raw.items.map((item) => toScannedBatch(item, byId)), locations };
}
