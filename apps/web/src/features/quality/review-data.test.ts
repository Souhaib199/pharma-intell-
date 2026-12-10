import { describe, expect, it } from 'vitest';

import {
  type GateFailure,
  type ReviewBatch,
  allInspectionsPassed,
  daysWaiting,
  hasFailedInspection,
  isOpen,
  releaseBlockers,
  releaseOutcome,
  sortQueue,
} from './review-data';

const NOW = Date.UTC(2026, 11, 10, 12);

/** The whole lot in one place, held for one reason. */
function heldAs(failure: GateFailure): ReviewBatch {
  return batch({
    placements: [
      {
        locationId: 'l1',
        locationCode: 'STG',
        locationName: 'Staging',
        quantity: 240,
        sellableAfterRelease: false,
        failures: [failure],
      },
    ],
    unitsSellableAfterRelease: 0,
    unitsHeldAfterRelease: 240,
  });
}

function batch(over: Partial<ReviewBatch> = {}): ReviewBatch {
  return {
    id: 'b',
    batchNumber: 'AMX-4471',
    productName: 'Amoxicilline 500 mg',
    storageClass: 'ambient',
    quantity: 240,
    expiryDate: '2028-06-30',
    receivedAt: new Date(NOW - 86_400_000).toISOString(),
    status: 'under_review',
    placements: [
      {
        locationId: 'l1',
        locationCode: 'A-03',
        locationName: 'Allée A-03',
        quantity: 240,
        sellableAfterRelease: true,
        failures: [],
      },
    ],
    unitsSellableAfterRelease: 240,
    unitsHeldAfterRelease: 0,
    declared: {
      productName: 'Amoxicilline 500 mg',
      productCode: 'SAI-AMX-500',
      batchNumber: 'AMX-4471',
      expiryDate: '2028-06-30',
      quantity: 240,
      supplier: 'SAIDAL',
      doubtful: [],
    },
    inspections: [
      {
        id: 'i',
        testType: 'identity',
        status: 'passed',
        laboratoryReference: null,
        testDate: null,
        resultSummary: null,
      },
    ],
    certificates: [
      {
        id: 'c',
        certificateType: 'analysis',
        certificateNumber: 'BA-1',
        issuingEntity: 'SAIDAL',
        issueDate: '2026-11-28',
        fileName: 'ba.pdf',
      },
    ],
    ...over,
  };
}

describe('what stops a release', () => {
  it('nothing, when the identity is confirmed and the paperwork is there', () => {
    expect(releaseBlockers(batch(), true)).toEqual([]);
  });

  it('an unconfirmed identity, because the details came off a photograph', () => {
    expect(releaseBlockers(batch(), false)).toContain('identity_unconfirmed');
  });

  it('a batch still in quarantine, which has not been picked up for review', () => {
    expect(releaseBlockers(batch({ status: 'quarantined' }), true)).toContain('not_under_review');
  });

  it('an inspection nobody has finished', () => {
    const waiting = batch({
      inspections: [
        {
          id: 'i',
          testType: 'identity',
          status: 'pending',
          laboratoryReference: null,
          testDate: null,
          resultSummary: null,
        },
      ],
    });
    expect(releaseBlockers(waiting, true)).toContain('inspection_pending');
  });

  it('a failed inspection, which is reported as failed and not merely pending', () => {
    const failed = batch({
      inspections: [
        {
          id: 'i',
          testType: 'cold_chain',
          status: 'failed',
          laboratoryReference: null,
          testDate: null,
          resultSummary: null,
        },
      ],
    });
    const blockers = releaseBlockers(failed, true);
    expect(blockers).toContain('inspection_failed');
    expect(blockers).not.toContain('inspection_pending');
  });

  it('a missing certificate', () => {
    expect(releaseBlockers(batch({ certificates: [] }), true)).toContain('no_certificate');
  });
});

describe('what releasing actually does', () => {
  it('puts the whole lot on sale when it is already on a suitable pick face', () => {
    expect(releaseOutcome(batch())).toEqual({
      unitsSellable: 240,
      unitsHeld: 0,
      heldReason: null,
    });
  });

  it('holds a lot that is still in the quarantine bay', () => {
    // The pharmacist signs, nothing appears for sale, and nobody told them
    // why. Saying it beforehand is the whole point of the panel.
    expect(releaseOutcome(heldAs('not_pickable_location'))).toEqual({
      unitsSellable: 0,
      unitsHeld: 240,
      heldReason: 'not_pickable_location',
    });
  });

  it('holds a lot whose location does not suit it, and says that instead', () => {
    expect(releaseOutcome(heldAs('wrong_temperature')).heldReason).toBe('wrong_temperature');
  });

  it('names the reason holding the most stock, not the first one seen', () => {
    // Two problems in two aisles. Sending the warehouse after the smaller
    // one wastes the trip, so the bigger pile decides what gets named.
    const split = batch({
      placements: [
        {
          locationId: 'l1',
          locationCode: 'STG',
          locationName: 'Staging',
          quantity: 40,
          sellableAfterRelease: false,
          failures: ['not_pickable_location'],
        },
        {
          locationId: 'l2',
          locationCode: 'C-04',
          locationName: 'Allée sèche',
          quantity: 200,
          sellableAfterRelease: false,
          failures: ['wrong_temperature'],
        },
      ],
      unitsSellableAfterRelease: 0,
      unitsHeldAfterRelease: 240,
    });
    expect(releaseOutcome(split).heldReason).toBe('wrong_temperature');
    expect(releaseOutcome(split).unitsHeld).toBe(240);
  });

  it('reports a lot split between a good aisle and a bad one', () => {
    const split = batch({
      placements: [
        {
          locationId: 'l1',
          locationCode: 'A-03',
          locationName: 'Allée A-03',
          quantity: 100,
          sellableAfterRelease: true,
          failures: [],
        },
        {
          locationId: 'l2',
          locationCode: 'STG',
          locationName: 'Staging',
          quantity: 60,
          sellableAfterRelease: false,
          failures: ['not_pickable_location'],
        },
      ],
      unitsSellableAfterRelease: 100,
      unitsHeldAfterRelease: 60,
    });
    expect(releaseOutcome(split)).toEqual({
      unitsSellable: 100,
      unitsHeld: 60,
      heldReason: 'not_pickable_location',
    });
  });
});

describe('the queue', () => {
  it('puts a failed inspection above a long wait', () => {
    const old = batch({ id: 'old', receivedAt: new Date(NOW - 20 * 86_400_000).toISOString() });
    const failed = batch({
      id: 'failed',
      inspections: [
        {
          id: 'i',
          testType: 'cold_chain',
          status: 'failed',
          laboratoryReference: null,
          testDate: null,
          resultSummary: null,
        },
      ],
    });
    expect(sortQueue([old, failed], NOW).map((item) => item.id)).toEqual(['failed', 'old']);
  });

  it('then puts the longest wait first, because that is the most capital held', () => {
    const recent = batch({ id: 'recent' });
    const old = batch({ id: 'old', receivedAt: new Date(NOW - 9 * 86_400_000).toISOString() });
    expect(sortQueue([recent, old], NOW).map((item) => item.id)).toEqual(['old', 'recent']);
  });

  it('counts waiting days from receipt and never goes negative', () => {
    expect(daysWaiting(batch(), NOW)).toBe(1);
    const future = batch({ receivedAt: new Date(NOW + 86_400_000).toISOString() });
    expect(daysWaiting(future, NOW)).toBe(0);
  });

  it('treats quarantined and under-review as work for the pharmacist', () => {
    expect(isOpen(batch({ status: 'quarantined' }))).toBe(true);
    expect(isOpen(batch({ status: 'under_review' }))).toBe(true);
    expect(isOpen(batch({ status: 'released' }))).toBe(false);
    expect(isOpen(batch({ status: 'rejected' }))).toBe(false);
  });

  it('does not call an uninspected lot passed', () => {
    expect(allInspectionsPassed(batch({ inspections: [] }))).toBe(false);
    expect(hasFailedInspection(batch({ inspections: [] }))).toBe(false);
  });
});

describe('the outcome panel', () => {
  it('still reports held stock while the release is blocked', () => {
    // A lot in the wrong place is a second problem, independent of the
    // inspection, and the warehouse should hear about it now.
    const blocked = batch({
      ...heldAs('not_pickable_location'),
      inspections: [
        {
          id: 'i',
          testType: 'cold_chain',
          status: 'failed',
          laboratoryReference: null,
          testDate: null,
          resultSummary: null,
        },
      ],
    });
    expect(releaseBlockers(blocked, true)).toContain('inspection_failed');
    expect(releaseOutcome(blocked).unitsHeld).toBe(240);
    expect(releaseOutcome(blocked).unitsSellable).toBe(0);
  });
});
