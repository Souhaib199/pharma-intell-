/**
 * Put-away: the client-side half of gate three.
 *
 * The verdict is not worked out here. The server runs the gate — the same
 * function that decides what the depot may sell — and sends the set of
 * locations a lot may go to with the queue. This file only reads that
 * answer and arranges it for a storeman.
 *
 * It used to mirror the rule in TypeScript. Two copies of a regulation that
 * decides whether insulin ends up in a dry aisle is one copy too many, and
 * the browser's would eventually be the stale one.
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
};

export type ScannedBatch = {
  batchId: string;
  batchNumber: string;
  productName: string;
  productCode: string;
  storageClass: StorageClass;
  quantity: number;
  expiryDate: string;
  released: boolean;
  fromLocation: Location;
  /** Location ids the server will accept for this lot. */
  suitableLocationIds: readonly string[];
};

/** Mirrors REQUIRED_TEMPERATURE: controlled is a lock question, not a cold one. */
const REQUIRED_TEMPERATURE: Record<StorageClass, TemperatureClass> = {
  ambient: 'ambient',
  refrigerated: 'refrigerated',
  frozen: 'frozen',
  controlled: 'ambient',
};

export type GateFailure =
  'not_released' | 'not_pickable_location' | 'wrong_temperature' | 'not_secure';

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

/**
 * Whether this lot may go here, and if not, the reason to show.
 *
 * Suitability is the server's answer. The reasons are worked out locally
 * only to explain a refusal the server has already made — getting an
 * explanation wrong is a poor message; getting the verdict wrong is ruined
 * stock, and the verdict is not ours to get wrong.
 */
export function evaluate(batch: ScannedBatch, location: Location): Verdict {
  const suitable = batch.suitableLocationIds.includes(location.id);
  const failures: GateFailure[] = [];

  if (!suitable) {
    if (location.purpose !== 'storage' && location.purpose !== 'cold_room') {
      failures.push('not_pickable_location');
    }
    if (location.temperature !== requiredTemperature(batch.storageClass)) {
      failures.push('wrong_temperature');
    }
    if (needsSecure(batch.storageClass) && !location.secure) failures.push('not_secure');
  }

  // Quality release is a separate gate and not the storeman's to clear, so
  // it is reported but does not make the location itself wrong. Putting an
  // unreleased lot on a pick face is correct and ordinary; it simply will
  // not be sellable until the pharmacist signs.
  return {
    suitable,
    failures: batch.released ? failures : [...failures, 'not_released'],
    sellableAfter: suitable && batch.released,
  };
}

/**
 * Locations worth offering, best first.
 *
 * Suitable ones first, then alphabetically, so the obvious choice is the
 * top of the list and the storeman does not have to read the whole depot.
 * Unsuitable locations stay in the list rather than being hidden: the
 * carton has to go somewhere, and a quarantine bay is sometimes the right
 * answer.
 */
export function rankLocations(batch: ScannedBatch, locations: Location[]): Location[] {
  return [...locations].sort((a, b) => {
    const fit = Number(evaluate(batch, b).suitable) - Number(evaluate(batch, a).suitable);
    if (fit !== 0) return fit;
    return a.code.localeCompare(b.code);
  });
}

export function temperatureKey(value: TemperatureClass): string {
  return `warehouse.temp_${value}`;
}
