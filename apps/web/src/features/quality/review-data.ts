/**
 * The pharmacist's gate.
 *
 * Two jobs on one screen, in the order they are actually done:
 *
 *   1. Re-confirm what was booked in. The accountant read the identity off
 *      a photographed invoice; the pharmacist checks it against the carton
 *      in front of them. A product matched to the wrong catalogue line is
 *      a recall that searches for the wrong thing.
 *
 *   2. Decide. Released, rejected, or still waiting on a certificate.
 *
 * Release is a regulated act by the pharmacien directeur technique, so the
 * screen shows the consequence before the signature: how many units go on
 * sale, or why they will not even after release.
 */

export type BatchQualityStatus = 'quarantined' | 'under_review' | 'released' | 'rejected';
export type InspectionStatus = 'pending' | 'passed' | 'failed';

export type Inspection = {
  id: string;
  testType: string;
  status: InspectionStatus;
  laboratoryReference: string | null;
  testDate: string | null;
  resultSummary: string | null;
};

export type Certificate = {
  id: string;
  certificateType: string;
  certificateNumber: string;
  issuingEntity: string;
  issueDate: string;
  fileName: string;
};

/** What the accountant's reading said, for the pharmacist to confirm. */
export type DeclaredIdentity = {
  productName: string;
  productCode: string;
  batchNumber: string;
  expiryDate: string;
  quantity: number;
  supplier: string;
  /** Fields the reader was unsure about, which is where to look first. */
  doubtful: string[];
};

export type ReviewBatch = {
  id: string;
  batchNumber: string;
  productName: string;
  storageClass: 'ambient' | 'refrigerated' | 'frozen' | 'controlled';
  quantity: number;
  expiryDate: string;
  receivedAt: string;
  status: BatchQualityStatus;
  /** Where the stock physically is. Release alone does not move it. */
  locationCode: string;
  locationIsPickFace: boolean;
  locationSuitsProduct: boolean;
  declared: DeclaredIdentity;
  inspections: Inspection[];
  certificates: Certificate[];
};

export const OPEN_STATUSES: BatchQualityStatus[] = ['quarantined', 'under_review'];

export function isOpen(batch: ReviewBatch): boolean {
  return OPEN_STATUSES.includes(batch.status);
}

/** Days the stock has been sitting unreleased. Capital, standing still. */
export function daysWaiting(batch: ReviewBatch, now: number): number {
  return Math.max(0, Math.floor((now - new Date(batch.receivedAt).getTime()) / 86_400_000));
}

export function allInspectionsPassed(batch: ReviewBatch): boolean {
  return (
    batch.inspections.length > 0 && batch.inspections.every((item) => item.status === 'passed')
  );
}

export function hasFailedInspection(batch: ReviewBatch): boolean {
  return batch.inspections.some((item) => item.status === 'failed');
}

export function pendingInspections(batch: ReviewBatch): Inspection[] {
  return batch.inspections.filter((item) => item.status === 'pending');
}

export type ReleaseBlocker =
  | 'not_under_review'
  | 'inspection_pending'
  | 'inspection_failed'
  | 'no_certificate'
  | 'identity_unconfirmed';

/**
 * Why release is not available yet.
 *
 * Identity confirmation is a blocker rather than a nag: the whole point of
 * the re-check is that nobody releases a lot whose identity came from an
 * unverified reading of a photograph.
 */
export function releaseBlockers(batch: ReviewBatch, identityConfirmed: boolean): ReleaseBlocker[] {
  const blockers: ReleaseBlocker[] = [];
  if (batch.status !== 'under_review') blockers.push('not_under_review');
  if (!identityConfirmed) blockers.push('identity_unconfirmed');
  if (hasFailedInspection(batch)) blockers.push('inspection_failed');
  else if (pendingInspections(batch).length > 0) blockers.push('inspection_pending');
  if (batch.certificates.length === 0) blockers.push('no_certificate');
  return blockers;
}

export type ReleaseOutcome = {
  /** Units that go on sale the moment the signature lands. */
  unitsSellable: number;
  /** Units released but still not sellable, and why. */
  unitsHeld: number;
  heldReason: 'not_a_pick_face' | 'wrong_conditions' | null;
};

/**
 * What releasing actually does to the stock.
 *
 * Shown before the signature because release is not the last gate. A lot
 * released while it sits in the quarantine bay stays unsellable until
 * someone puts it away, and a pharmacist who signs expecting stock to
 * appear and finds none will stop trusting the screen.
 */
export function releaseOutcome(batch: ReviewBatch): ReleaseOutcome {
  if (!batch.locationSuitsProduct) {
    return { unitsSellable: 0, unitsHeld: batch.quantity, heldReason: 'wrong_conditions' };
  }
  if (!batch.locationIsPickFace) {
    return { unitsSellable: 0, unitsHeld: batch.quantity, heldReason: 'not_a_pick_face' };
  }
  return { unitsSellable: batch.quantity, unitsHeld: 0, heldReason: null };
}

/**
 * Oldest first, and failed inspections to the top.
 *
 * A failed test is a decision waiting to be made; everything else is work
 * waiting to be done, and the longest wait is the most capital held.
 */
export function sortQueue(batches: ReviewBatch[], now: number): ReviewBatch[] {
  return [...batches].sort((a, b) => {
    const failed = Number(hasFailedInspection(b)) - Number(hasFailedInspection(a));
    if (failed !== 0) return failed;
    return daysWaiting(b, now) - daysWaiting(a, now);
  });
}
