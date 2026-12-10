import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useQuery } from '@tanstack/react-query';
import { Loader2 } from 'lucide-react';

import { cn } from '../../lib/cn';
import { qty } from '../../lib/format';
import { api } from '../../lib/api/client';

/**
 * What arrived, counted at the door.
 *
 * Marking a delivery done without counting means the invoice bills what
 * was picked rather than what the pharmacy received, and a short delivery
 * becomes a credit note and an argument a month later. The count is the
 * record that stops that, so it is taken before the delivery closes.
 *
 * Per batch, not per product: a recall asks which lot went where, and a
 * line that was picked from two lots has two answers.
 */

export type ProofLine = {
  batchId: string;
  batchNumber: string;
  productName: string;
  shipped: number;
};

export type ProofInput = {
  receivedBy: string;
  capacity: string;
  counted: Record<string, number>;
};

const CAPACITIES = ['pharmacist', 'pharmacy_employee', 'owner', 'other'] as const;

type ApiFulfillment = {
  id: string;
  order_id: string;
  status: string;
  lines: {
    batch_id: string;
    batch_number: string;
    product_name: string;
    quantity: number;
  }[];
};

/** The pick behind this order, which is what was actually loaded. */
export function useProofLines(orderId: string | null, enabled: boolean) {
  const query = useQuery({
    queryKey: ['desk', 'fulfillment', orderId],
    enabled: enabled && Boolean(orderId),
    queryFn: async () => {
      const page = (await api.get('/api/v1/fulfillments', { page: 1, page_size: 50 })) as {
        items?: ApiFulfillment[];
      };
      const pick = (page.items ?? []).find(
        (item) => item.order_id === orderId && item.status !== 'cancelled',
      );
      if (!pick) return [] as ProofLine[];
      const full = (await api.getAt<ApiFulfillment>(`/api/v1/fulfillments/${pick.id}`)) ?? pick;
      return (full.lines ?? []).map((line) => ({
        batchId: line.batch_id,
        batchNumber: line.batch_number,
        productName: line.product_name,
        shipped: line.quantity,
      }));
    },
  });
  return { lines: (query.data ?? []) as ProofLine[], loading: query.isPending };
}

export function DeliveryProofForm({
  lines,
  loading,
  value,
  onChange,
}: {
  lines: ProofLine[];
  loading: boolean;
  value: ProofInput;
  onChange: (next: ProofInput) => void;
}) {
  const { t } = useTranslation();
  const [touched, setTouched] = useState(false);

  // Default every line to what was loaded. Somebody counting agrees far
  // more often than they disagree, and typing the same number twenty
  // times is how counts stop being counted.
  useEffect(() => {
    if (touched || lines.length === 0) return;
    onChange({
      ...value,
      counted: Object.fromEntries(lines.map((line) => [line.batchId, line.shipped])),
    });
    setTouched(true);
  }, [lines, touched, value, onChange]);

  if (loading) {
    return (
      <p className="mt-3 flex items-center gap-2 text-[0.6875rem] text-ink-500">
        <Loader2 className="size-3 animate-spin" aria-hidden />
        {t('common.loading')}
      </p>
    );
  }

  return (
    <div className="mt-3 space-y-3">
      <div className="grid gap-3 sm:grid-cols-2">
        <label className="block">
          <span className="mb-1 block text-[0.6875rem] text-ink-500">{t('desk.received_by')}</span>
          <input
            value={value.receivedBy}
            onChange={(event) => onChange({ ...value, receivedBy: event.target.value })}
            dir="auto"
            maxLength={160}
            className="w-full rounded-lg border border-ink-300 px-3 py-2 text-xs text-ink-900 focus:outline-2 focus:outline-brand-600"
          />
        </label>
        <label className="block">
          <span className="mb-1 block text-[0.6875rem] text-ink-500">{t('desk.capacity')}</span>
          <select
            value={value.capacity}
            onChange={(event) => onChange({ ...value, capacity: event.target.value })}
            className="w-full rounded-lg border border-ink-300 bg-white px-3 py-2 text-xs text-ink-900 focus:outline-2 focus:outline-brand-600"
          >
            {CAPACITIES.map((item) => (
              <option key={item} value={item}>
                {t(`desk.capacity_${item}`)}
              </option>
            ))}
          </select>
        </label>
      </div>

      <ul className="divide-y divide-ink-100 rounded-lg ring-1 ring-ink-200">
        {lines.map((line) => {
          const counted = value.counted[line.batchId] ?? line.shipped;
          const short = counted < line.shipped;
          return (
            <li key={line.batchId} className="flex items-center gap-3 px-3 py-2">
              <div className="min-w-0 flex-1">
                <p dir="auto" className="truncate text-xs text-ink-900">
                  {line.productName}
                </p>
                <p className="code truncate text-[0.625rem] text-ink-400">
                  <bdi>{line.batchNumber}</bdi>
                </p>
              </div>
              <span className="shrink-0 text-[0.6875rem] text-ink-500 tabular-nums">
                <bdi>
                  {t('desk.loaded')} {qty(line.shipped)}
                </bdi>
              </span>
              <input
                type="number"
                min={0}
                max={line.shipped}
                value={counted}
                onChange={(event) =>
                  onChange({
                    ...value,
                    counted: {
                      ...value.counted,
                      [line.batchId]: Math.max(
                        0,
                        Math.min(line.shipped, Number(event.target.value) || 0),
                      ),
                    },
                  })
                }
                dir="ltr"
                aria-label={t('desk.received_count')}
                className={cn(
                  'w-20 shrink-0 rounded-lg border px-2 py-1.5 text-end text-xs tabular-nums focus:outline-2 focus:outline-brand-600',
                  short
                    ? 'border-sev-critical font-semibold text-sev-critical'
                    : 'border-ink-300 text-ink-900',
                )}
              />
            </li>
          );
        })}
      </ul>
    </div>
  );
}

export function emptyProof(): ProofInput {
  return { receivedBy: '', capacity: 'pharmacist', counted: {} };
}

export function proofPayload(value: ProofInput) {
  return {
    source: 'order_desk',
    received_by_name: value.receivedBy.trim(),
    received_by_capacity: value.capacity,
    counted: Object.entries(value.counted).map(([batch_id, received_quantity]) => ({
      batch_id,
      received_quantity,
    })),
  };
}
