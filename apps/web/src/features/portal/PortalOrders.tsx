import { useTranslation } from 'react-i18next';
import { Check, PackageCheck, Truck } from 'lucide-react';

import { cn } from '../../lib/cn';
import { money, qty } from '../../lib/format';
import { PORTAL_ORDERS } from './demo-orders';
import {
  type PortalOrder,
  STAGES,
  needsReceiptConfirmation,
  orderTotal,
  shortfall,
  stageIndex,
} from './orders-data';

/**
 * Four stages, not eight statuses.
 *
 * `ready` and `partially_fulfilled` are warehouse words. A pharmacist
 * wants to know whether it has left and whether all of it arrived.
 */
function Progress({ order }: { order: PortalOrder }) {
  const { t } = useTranslation();
  const reached = stageIndex(order.status);
  return (
    <ol className="flex items-center gap-1">
      {STAGES.map((stage, index) => {
        const done = index <= reached;
        return (
          <li key={stage} className="flex min-w-0 flex-1 flex-col gap-1.5">
            <span
              className={cn(
                'h-1 rounded-full',
                done ? 'bg-accent-500' : 'bg-ink-200',
                index === reached && 'bg-brand-600',
              )}
              aria-hidden
            />
            <span
              className={cn(
                'truncate text-[0.6875rem]',
                index === reached
                  ? 'font-semibold text-brand-700'
                  : done
                    ? 'text-ink-500'
                    : 'text-ink-300',
              )}
            >
              {t(`portal.stage_${stage}`)}
            </span>
          </li>
        );
      })}
    </ol>
  );
}

function OrderCard({ order }: { order: PortalOrder }) {
  const { t } = useTranslation();
  const gaps = shortfall(order);
  const awaiting = needsReceiptConfirmation(order);

  return (
    <article className="rounded-(--radius-card) bg-white p-4 shadow-(--shadow-card)">
      <header className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="code text-[0.8125rem] font-medium text-ink-900">
            <bdi>{order.orderNumber}</bdi>
          </p>
          {order.deliveryNumber ? (
            <p className="mt-0.5 flex items-center gap-1.5 text-xs text-ink-500">
              <Truck className="size-3.5 shrink-0" aria-hidden />
              <span className="code">
                <bdi>{order.deliveryNumber}</bdi>
              </span>
            </p>
          ) : null}
        </div>
        <p className="shrink-0 text-sm font-semibold text-ink-900 tabular-nums">
          <bdi>{money(orderTotal(order))}</bdi>
        </p>
      </header>

      <div className="mt-4">
        <Progress order={order} />
      </div>

      {/* Three bare numbers in a row are a guess. One tiny header per card
          costs a line and removes the guess. */}
      <div className="mt-4 flex items-baseline gap-3 border-b border-ink-100 pb-1.5">
        <span className="min-w-0 flex-1" />
        <span className="shrink-0 text-[0.625rem] text-ink-400">{t('portal.ordered')}</span>
        <span className="w-10 shrink-0 text-end text-[0.625rem] text-ink-400">
          {t('portal.shipped')}
        </span>
        <span className="w-10 shrink-0 text-end text-[0.625rem] text-ink-400">
          {t('portal.received')}
        </span>
      </div>

      <ul className="mt-2 space-y-2">
        {order.lines.map((line) => (
          <li key={line.productName} className="flex items-baseline gap-3">
            <span dir="auto" className="min-w-0 flex-1 truncate text-sm text-ink-700">
              {line.productName}
            </span>
            {/* Ordered, shipped and received side by side: the pharmacist
                can see where a number changed without doing arithmetic. */}
            <span className="shrink-0 text-xs text-ink-400 tabular-nums">
              <bdi>{qty(line.ordered)}</bdi>
            </span>
            {line.shipped !== null ? (
              <span
                className={cn(
                  'w-10 shrink-0 text-end text-xs tabular-nums',
                  line.shipped < line.ordered ? 'font-medium text-warn-700' : 'text-ink-600',
                )}
              >
                <bdi>{qty(line.shipped)}</bdi>
              </span>
            ) : (
              <span className="w-10 shrink-0 text-end text-xs text-ink-300">—</span>
            )}
            {line.received !== null ? (
              <span
                className={cn(
                  'w-10 shrink-0 text-end text-xs tabular-nums',
                  line.received < (line.shipped ?? line.ordered)
                    ? 'font-semibold text-sev-critical'
                    : 'text-accent-700',
                )}
              >
                <bdi>{qty(line.received)}</bdi>
              </span>
            ) : (
              <span className="w-10 shrink-0 text-end text-xs text-ink-300">—</span>
            )}
          </li>
        ))}
      </ul>

      {gaps.notShipped > 0 || gaps.notReceived > 0 ? (
        <div className="mt-3 space-y-1">
          {/* Two different problems, kept apart: one is the depot's and one
              is the delivery's, and chasing one should not surface the
              other. */}
          {gaps.notShipped > 0 ? (
            <p className="rounded-lg bg-warn-100 px-3 py-1.5 text-xs text-warn-700">
              <bdi>
                {qty(gaps.notShipped)} {t('portal.not_shipped')}
              </bdi>
            </p>
          ) : null}
          {gaps.notReceived > 0 ? (
            <p className="rounded-lg bg-danger-100 px-3 py-1.5 text-xs text-sev-critical">
              <bdi>
                {qty(gaps.notReceived)} {t('portal.not_received')}
              </bdi>
            </p>
          ) : null}
        </div>
      ) : null}

      {awaiting ? (
        <div className="mt-4 rounded-lg bg-brand-50 p-3">
          <p className="text-xs font-medium text-brand-800">{t('portal.confirm_receipt_hint')}</p>
          <button
            type="button"
            className="mt-2 flex h-11 w-full items-center justify-center gap-2 rounded-lg bg-brand-600 text-sm font-semibold text-white"
          >
            <PackageCheck className="size-4" aria-hidden />
            {t('portal.confirm_receipt')}
          </button>
        </div>
      ) : null}

      {order.receivedBy ? (
        <p className="mt-3 flex items-center gap-1.5 text-xs text-ink-500">
          <Check className="size-3.5 shrink-0 text-accent-600" aria-hidden />
          {t('portal.received_by')} <bdi className="text-ink-700">{order.receivedBy}</bdi>
        </p>
      ) : null}
    </article>
  );
}

export function PortalOrders() {
  const { t } = useTranslation();
  return (
    <div className="px-4 pt-5 pb-28">
      <h1 className="text-lg font-semibold text-ink-900">{t('portal.orders_title')}</h1>
      <div className="mt-4 space-y-3">
        {PORTAL_ORDERS.map((order) => (
          <OrderCard key={order.id} order={order} />
        ))}
      </div>
    </div>
  );
}
