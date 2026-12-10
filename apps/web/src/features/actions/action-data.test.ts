import { describe, expect, it } from 'vitest';

import {
  type Action,
  EMPTY_FILTERS,
  type RoleKey,
  applyActionFilters,
  availableVerbs,
  cannotWork,
  dueVerdict,
  elapsedFraction,
  inScope,
  isOverdue,
  rolesVisibleTo,
  sortQueue,
  summarise,
  withheldReason,
} from './action-data';

const NOW = Date.UTC(2026, 2, 1, 12, 0);

function make(overrides: Partial<Action> = {}): Action {
  return {
    id: 'x',
    reference: 'ACT-2026-00001',
    trigger_code: 'finance.payment_overdue',
    severity: 'normal',
    title: 'Something diverged',
    description: null,
    source_label: null,
    assigned_role: 'comptable',
    assigned_user_name: null,
    status: 'open',
    due_at: new Date(NOW + 3_600_000).toISOString(),
    closed_at: null,
    requires_evidence: false,
    reopened_count: 0,
    excused_minutes: 0,
    created_at: new Date(NOW - 3_600_000).toISOString(),
    transitions: [],
    evidence: [],
    ...overrides,
  };
}

describe('overdue', () => {
  it('is computed, so work can be in progress and late at once', () => {
    const late = make({ status: 'in_progress', due_at: new Date(NOW - 1).toISOString() });
    expect(isOverdue(late, NOW)).toBe(true);
    expect(late.status).toBe('in_progress');
  });

  it('is never true once an action is closed', () => {
    const closed = make({
      status: 'closed',
      due_at: new Date(NOW - 86_400_000).toISOString(),
      closed_at: new Date(NOW - 90_000_000).toISOString(),
    });
    expect(isOverdue(closed, NOW)).toBe(false);
  });

  it('is false with no due date rather than throwing', () => {
    expect(isOverdue(make({ due_at: null }), NOW)).toBe(false);
  });
});

describe('queue order', () => {
  it('puts late work above critical work that is still inside its SLA', () => {
    const lateNormal = make({ id: 'late', due_at: new Date(NOW - 1).toISOString() });
    const criticalOnTime = make({ id: 'crit', severity: 'critical' });
    expect(sortQueue([criticalOnTime, lateNormal], NOW).map((a) => a.id)).toEqual(['late', 'crit']);
  });

  it('ranks by severity, then by the nearest due date', () => {
    const rows = [
      make({ id: 'low', severity: 'low' }),
      make({ id: 'crit', severity: 'critical' }),
      make({ id: 'high', severity: 'high' }),
      make({ id: 'high-sooner', severity: 'high', due_at: new Date(NOW + 60_000).toISOString() }),
    ];
    expect(sortQueue(rows, NOW).map((a) => a.id)).toEqual(['crit', 'high-sooner', 'high', 'low']);
  });

  it('sends actions with no due date to the end instead of the front', () => {
    const rows = [make({ id: 'undated', due_at: null }), make({ id: 'dated' })];
    expect(sortQueue(rows, NOW).map((a) => a.id)).toEqual(['dated', 'undated']);
  });
});

describe('filters', () => {
  const viewer = { name: 'Karim Hadji' };
  const rows = [
    make({ id: 'q', assigned_role: 'quality_pharmacist', severity: 'critical' }),
    make({ id: 'c', assigned_role: 'comptable', assigned_user_name: 'Karim Hadji' }),
    make({ id: 'late', due_at: new Date(NOW - 1).toISOString() }),
  ];

  it('narrows by role, severity and assignee', () => {
    const byRole = applyActionFilters(
      rows,
      { role: 'comptable', severity: null, overdueOnly: false, mineOnly: false, openOnly: false },
      NOW,
      viewer,
    );
    expect(byRole.map((a) => a.id)).toEqual(['c', 'late']);

    const mine = applyActionFilters(
      rows,
      { role: null, severity: null, overdueOnly: false, mineOnly: true, openOnly: false },
      NOW,
      viewer,
    );
    expect(mine.map((a) => a.id)).toEqual(['c']);

    const overdue = applyActionFilters(
      rows,
      { role: null, severity: null, overdueOnly: true, mineOnly: false, openOnly: false },
      NOW,
      viewer,
    );
    expect(overdue.map((a) => a.id)).toEqual(['late']);
  });

  it('combines filters rather than replacing them', () => {
    const none = applyActionFilters(
      rows,
      {
        role: 'quality_pharmacist',
        severity: null,
        overdueOnly: true,
        mineOnly: false,
        openOnly: false,
      },
      NOW,
      viewer,
    );
    expect(none).toEqual([]);
  });
});

describe('summary', () => {
  it('counts open, late and critical separately', () => {
    const rows = [
      make({ id: '1', status: 'in_progress', due_at: new Date(NOW - 1).toISOString() }),
      make({ id: '2', severity: 'critical' }),
      make({
        id: '3',
        status: 'closed',
        closed_at: new Date(NOW - 86_400_000).toISOString(),
      }),
      make({
        id: '4',
        status: 'closed',
        closed_at: new Date(NOW - 30 * 86_400_000).toISOString(),
      }),
    ];
    expect(summarise(rows, NOW)).toEqual({
      overdue: 1,
      open: 2,
      critical: 1,
      closedThisWeek: 1,
      awaitingReview: 0,
    });
  });

  it('does not count a critical action that is already closed as outstanding', () => {
    const rows = [
      make({
        severity: 'critical',
        status: 'closed',
        closed_at: new Date(NOW - 1000).toISOString(),
      }),
    ];
    expect(summarise(rows, NOW).critical).toBe(0);
  });
});

describe('what a role may do', () => {
  it('never offers the owner the work, only the review', () => {
    const working = make({ status: 'in_progress' });
    const verbs = availableVerbs(working, 'owner');
    expect(verbs).not.toContain('submit');
    expect(verbs).not.toContain('evidence');
    // The owner can still say it is not a real problem, or that the delay
    // was not the owner's fault. Those are review calls, not the work.
    expect(verbs).toEqual(['reject', 'excuse']);
    expect(cannotWork('owner')).toBe(true);

    const submitted = make({ status: 'pending_review' });
    expect(availableVerbs(submitted, 'owner')).toContain('close');
  });

  it('tells a read-only account it is read-only, not that it reviews', () => {
    const closed = make({ status: 'closed', closed_at: new Date(NOW).toISOString() });
    expect(availableVerbs(closed, 'auditor')).toEqual([]);
    expect(withheldReason(closed, 'auditor')).toBe('actions.guard_read_only');
    expect(withheldReason(closed, 'owner')).toBe(null);
  });

  it('lets the warehouse work a variance but never close it', () => {
    const variance = make({
      assigned_role: 'warehouse',
      status: 'in_progress',
      requires_evidence: true,
    });
    const verbs = availableVerbs(variance, 'warehouse');
    expect(verbs).toContain('submit');
    expect(verbs).not.toContain('close');
    expect(availableVerbs({ ...variance, status: 'pending_review' }, 'warehouse')).toEqual([]);
  });

  it('keeps functions apart', () => {
    const quality = make({ assigned_role: 'quality_pharmacist' });
    const finance = make({ assigned_role: 'comptable' });
    expect(inScope(quality, 'order_desk')).toBe(false);
    expect(inScope(finance, 'warehouse')).toBe(false);
    expect(availableVerbs(quality, 'order_desk')).toEqual([]);
    expect(withheldReason(quality, 'order_desk')).toBe('actions.guard_not_yours');
  });

  it('lets the owner see every queue', () => {
    const roles: RoleKey[] = ['quality_pharmacist', 'comptable', 'order_desk', 'warehouse'];
    for (const role of roles) {
      expect(inScope(make({ assigned_role: role }), 'owner')).toBe(true);
      expect(inScope(make({ assigned_role: role }), 'auditor')).toBe(true);
    }
  });

  it('offers a reopen on finished work and nothing else', () => {
    const closed = make({ status: 'closed', closed_at: new Date(NOW).toISOString() });
    expect(availableVerbs(closed, 'comptable')).toEqual(['reopen']);
    expect(availableVerbs(closed, 'warehouse')).toEqual([]);
  });

  it('only offers excusing a delay where there is a clock to move', () => {
    expect(availableVerbs(make({ due_at: null }), 'owner')).not.toContain('excuse');
    expect(availableVerbs(make(), 'comptable')).toContain('excuse');
  });
});

describe('the open-only default', () => {
  it('hides finished work, because a queue is what is left to do', () => {
    const rows = [
      make({ id: 'open' }),
      make({ id: 'done', status: 'closed', closed_at: new Date(NOW).toISOString() }),
      make({ id: 'dropped', status: 'rejected', closed_at: new Date(NOW).toISOString() }),
    ];
    const shown = applyActionFilters(rows, EMPTY_FILTERS, NOW, { name: 'nobody' });
    expect(shown.map((a) => a.id)).toEqual(['open']);
  });

  it('shows everything once the filter is turned off', () => {
    const rows = [
      make({ id: 'open' }),
      make({ id: 'done', status: 'closed', closed_at: new Date(NOW).toISOString() }),
    ];
    const shown = applyActionFilters(rows, { ...EMPTY_FILTERS, openOnly: false }, NOW, {
      name: 'nobody',
    });
    expect(shown).toHaveLength(2);
  });
});

describe('the due verdict', () => {
  it('does not read a passed deadline on finished work as time remaining', () => {
    const closed = make({
      status: 'closed',
      due_at: new Date(NOW - 2 * 86_400_000).toISOString(),
      closed_at: new Date(NOW - 3 * 86_400_000).toISOString(),
    });
    expect(dueVerdict(closed, NOW)).toEqual({ kind: 'done' });
  });

  it('reports the lateness as a positive amount, with the sign in the kind', () => {
    const late = make({ due_at: new Date(NOW - 3_600_000).toISOString() });
    expect(dueVerdict(late, NOW)).toEqual({ kind: 'late', ms: 3_600_000 });
  });

  it('reports remaining time on work still inside its SLA', () => {
    expect(dueVerdict(make(), NOW)).toEqual({ kind: 'due', ms: 3_600_000 });
  });

  it('says so when there is no clock at all', () => {
    expect(dueVerdict(make({ due_at: null }), NOW)).toEqual({ kind: 'none' });
  });
});

describe('which queues a viewer can see', () => {
  it('gives the owner and the auditor all of them', () => {
    for (const viewer of ['owner', 'auditor'] as RoleKey[]) {
      expect(rolesVisibleTo(viewer).sort()).toEqual(
        ['auditor', 'comptable', 'order_desk', 'owner', 'quality_pharmacist', 'warehouse'].sort(),
      );
    }
  });

  it('gives the order desk its own and the warehouse, not quality or finance', () => {
    expect(rolesVisibleTo('order_desk').sort()).toEqual(['order_desk', 'warehouse']);
  });

  it('agrees with inScope for every pair, so the chips cannot offer a dead filter', () => {
    const roles: RoleKey[] = [
      'owner',
      'quality_pharmacist',
      'comptable',
      'order_desk',
      'warehouse',
      'auditor',
    ];
    for (const viewer of roles) {
      for (const owned of roles) {
        expect(rolesVisibleTo(viewer).includes(owned)).toBe(
          inScope(make({ assigned_role: owned }), viewer),
        );
      }
    }
  });
});

describe('the rail that doubles as the clock', () => {
  it('reads nothing spent at the moment of detection', () => {
    const fresh = make({
      created_at: new Date(NOW).toISOString(),
      due_at: new Date(NOW + 3_600_000).toISOString(),
    });
    expect(elapsedFraction(fresh, NOW)).toBe(0);
  });

  it('reads half spent at the halfway mark', () => {
    const half = make({
      created_at: new Date(NOW - 1_800_000).toISOString(),
      due_at: new Date(NOW + 1_800_000).toISOString(),
    });
    expect(elapsedFraction(half, NOW)).toBeCloseTo(0.5);
  });

  it('goes past one once the deadline is behind, so late work can be drawn full', () => {
    const late = make({
      created_at: new Date(NOW - 3 * 3_600_000).toISOString(),
      due_at: new Date(NOW - 3_600_000).toISOString(),
    });
    expect(elapsedFraction(late, NOW)).toBeGreaterThan(1);
  });

  it('is zero with no deadline rather than dividing by nothing', () => {
    expect(elapsedFraction(make({ due_at: null }), NOW)).toBe(0);
  });

  it('survives a window that starts and ends at the same instant', () => {
    const instant = make({
      created_at: new Date(NOW).toISOString(),
      due_at: new Date(NOW).toISOString(),
    });
    expect(elapsedFraction(instant, NOW)).toBe(1);
  });
});

describe('work waiting on a reviewer', () => {
  it('is counted separately from open work, because it is a different queue', () => {
    const rows = [
      make({ id: 'mine', status: 'pending_review' }),
      make({ id: 'theirs', status: 'in_progress' }),
      make({ id: 'done', status: 'closed', closed_at: new Date(NOW).toISOString() }),
    ];
    const summary = summarise(rows, NOW);
    expect(summary.awaitingReview).toBe(1);
    expect(summary.open).toBe(2);
  });
});
