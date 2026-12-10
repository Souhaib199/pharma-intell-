/**
 * Put-away: the client-side half of gate three.
 *
 * The rule here mirrors `app/domains/inventory/gates.py`. It is not the
 * enforcement — the server refuses an unsuitable location and raises an
 * Action — it exists so a storeman is told before he walks the carton
 * across the depot, rather than after.
 */

export type TemperatureClass = 'ambient' | 'refrigerated' | 'frozen';
export type StorageClass = 'ambient' | 'refrigerated' | 'frozen' | 'controlled';
export type LocationPurpose = 'storage' | 'cold_room' | 'quarantine' | 'staging' | 'returns';

export type Location = {
  id: string;
  code: string;
  name: string;
  purpose: LocationPurpose;
  temperature: TemperatureClass;
  secure: boolean;
  freeSlots: number;
};

export type ScannedBatch = {
  batchNumber: string;
  productName: string;
  productCode: string;
  storageClass: StorageClass;
  quantity: number;
  expiryDate: string;
  released: boolean;
  fromLocation: Location;
};

/** Mirrors PICKABLE_PURPOSES on the server. */
const PICKABLE: LocationPurpose[] = ['storage', 'cold_room'];

/** Mirrors REQUIRED_TEMPERATURE: controlled is a lock question, not a cold one. */
const REQUIRED_TEMPERATURE: Record<StorageClass, TemperatureClass> = {
  ambient: 'ambient',
  refrigerated: 'refrigerated',
  frozen: 'frozen',
  controlled: 'ambient',
};

export type GateFailure =
  'not_released' | 'not_pickable_location' | 'wrong_temperature' | 'not_secure' | 'no_space';

export type Verdict = {
  suitable: boolean;
  failures: GateFailure[];
  /** Whether the stock becomes sellable once this move is confirmed. */
  sellableAfter: boolean;
};

export function requiredTemperature(storageClass: StorageClass): TemperatureClass {
  return REQUIRED_TEMPERATURE[storageClass];
}

export function needsSecure(storageClass: StorageClass): boolean {
  return storageClass === 'controlled';
}

export function evaluate(batch: ScannedBatch, location: Location): Verdict {
  const failures: GateFailure[] = [];

  if (!PICKABLE.includes(location.purpose)) failures.push('not_pickable_location');
  if (location.temperature !== requiredTemperature(batch.storageClass)) {
    failures.push('wrong_temperature');
  }
  if (needsSecure(batch.storageClass) && !location.secure) failures.push('not_secure');
  if (location.freeSlots < 1) failures.push('no_space');

  // Quality release is a separate gate and not the storeman's to clear, so
  // it is reported but does not make the location itself wrong. Moving an
  // unreleased lot onto a pick face is still refused server-side — that is
  // the batch_unreleased_in_sellable_location Action.
  const suitable = failures.length === 0;
  return {
    suitable,
    failures: batch.released ? failures : [...failures, 'not_released'],
    sellableAfter: suitable && batch.released,
  };
}

/**
 * Locations worth offering, best first.
 *
 * Suitable ones first, then by free space, so the obvious choice is the
 * top of the list and the storeman does not have to read the whole depot.
 * Unsuitable locations stay in the list rather than being hidden: the
 * carton has to go somewhere, and a quarantine bay is sometimes the right
 * answer.
 */
export function rankLocations(batch: ScannedBatch, locations: Location[]): Location[] {
  return [...locations].sort((a, b) => {
    const fit = Number(evaluate(batch, b).suitable) - Number(evaluate(batch, a).suitable);
    if (fit !== 0) return fit;
    return b.freeSlots - a.freeSlots;
  });
}

export function temperatureKey(value: TemperatureClass): string {
  return `warehouse.temp_${value}`;
}
