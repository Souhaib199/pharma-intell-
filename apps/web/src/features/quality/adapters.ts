import type {
  BatchQualityStatus,
  Certificate,
  GateFailure,
  Inspection,
  InspectionStatus,
  Placement,
  ReviewBatch,
} from './review-data';

/**
 * The server's quality payloads, in the shape this screen reads.
 *
 * Kept in one place so a contract change breaks here rather than scattered
 * through the rendering. The field names are the server's; everything below
 * this file speaks the screen's own vocabulary.
 */

export type ApiBatchSummary = {
  id: string;
  product_code: string;
  product_name: string;
  batch_number: string;
  expiry_date: string;
  quantity: number;
  quality_status: string;
  inspection_status: string;
  inspection_count: number;
  certificate_count: number;
  supplier_name: string | null;
  created_at: string;
};

export type ApiBatchDetail = ApiBatchSummary & {
  storage_class: string;
  inspections: {
    id: string;
    test_type: string;
    status: string;
    laboratory_reference: string | null;
    test_date: string | null;
    result_summary: string | null;
  }[];
  certificates: {
    id: string;
    certificate_type: string;
    certificate_number: string | null;
    issuing_entity: string;
    issue_date: string;
    original_filename: string;
  }[];
  placements: {
    location_id: string;
    location_code: string;
    location_name: string;
    quantity: number;
    available_quantity: number;
    sellable_after_release: boolean;
    failures: string[];
  }[];
  units_sellable_after_release: number;
  units_held_after_release: number;
};

const QUALITY_STATUSES: BatchQualityStatus[] = [
  'quarantined',
  'under_review',
  'released',
  'rejected',
];
const INSPECTION_STATUSES: InspectionStatus[] = ['pending', 'passed', 'failed'];
const STORAGE_CLASSES: ReviewBatch['storageClass'][] = [
  'ambient',
  'refrigerated',
  'frozen',
  'controlled',
];
const GATE_FAILURES: GateFailure[] = [
  'batch_blocked',
  'not_released',
  'rejected',
  'expired',
  'not_pickable_location',
  'wrong_temperature',
  'not_secure',
  'location_inactive',
];

/**
 * Narrow a server string to a known value, or fall back.
 *
 * A value this build has never heard of means the server is ahead of the
 * browser — a deploy in progress, or a stale tab. Falling back shows a
 * conservative screen instead of a blank one.
 */
function oneOf<T extends string>(allowed: T[], value: string, fallback: T): T {
  return (allowed as string[]).includes(value) ? (value as T) : fallback;
}

export function toInspection(raw: ApiBatchDetail['inspections'][number]): Inspection {
  return {
    id: raw.id,
    testType: raw.test_type,
    status: oneOf(INSPECTION_STATUSES, raw.status, 'pending'),
    laboratoryReference: raw.laboratory_reference,
    testDate: raw.test_date,
    resultSummary: raw.result_summary,
  };
}

export function toCertificate(raw: ApiBatchDetail['certificates'][number]): Certificate {
  return {
    id: raw.id,
    certificateType: raw.certificate_type,
    certificateNumber: raw.certificate_number ?? '—',
    issuingEntity: raw.issuing_entity,
    issueDate: raw.issue_date,
    fileName: raw.original_filename,
  };
}

export function toPlacement(raw: ApiBatchDetail['placements'][number]): Placement {
  return {
    locationId: raw.location_id,
    locationCode: raw.location_code,
    locationName: raw.location_name,
    quantity: raw.quantity,
    sellableAfterRelease: raw.sellable_after_release,
    // An unknown failure is dropped rather than rendered as a raw code: the
    // held quantity still shows, which is the part that matters.
    failures: raw.failures.filter((f): f is GateFailure => (GATE_FAILURES as string[]).includes(f)),
  };
}

/**
 * A row in the queue, before its detail has been fetched.
 *
 * The list endpoint carries no inspections, certificates or placements, so
 * those are empty until the pharmacist opens the lot. The screen must not
 * read an empty list as "no certificate": only the detail answers that.
 */
export function toQueueRow(raw: ApiBatchSummary, storageClass = 'ambient'): ReviewBatch {
  return {
    id: raw.id,
    batchNumber: raw.batch_number,
    productName: raw.product_name,
    storageClass: oneOf(STORAGE_CLASSES, storageClass, 'ambient'),
    quantity: raw.quantity,
    expiryDate: raw.expiry_date,
    receivedAt: raw.created_at,
    status: oneOf(QUALITY_STATUSES, raw.quality_status, 'quarantined'),
    placements: [],
    unitsSellableAfterRelease: 0,
    unitsHeldAfterRelease: 0,
    declared: {
      productName: raw.product_name,
      productCode: raw.product_code,
      batchNumber: raw.batch_number,
      expiryDate: raw.expiry_date,
      quantity: raw.quantity,
      supplier: raw.supplier_name ?? '—',
      doubtful: [],
    },
    inspections: [],
    certificates: [],
  };
}

export function toReviewBatch(raw: ApiBatchDetail): ReviewBatch {
  return {
    ...toQueueRow(raw, raw.storage_class),
    placements: raw.placements.map(toPlacement),
    unitsSellableAfterRelease: raw.units_sellable_after_release,
    unitsHeldAfterRelease: raw.units_held_after_release,
    inspections: raw.inspections.map(toInspection),
    certificates: raw.certificates.map(toCertificate),
  };
}
