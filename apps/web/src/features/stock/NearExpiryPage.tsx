import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ArrowRightLeft, CalendarClock, ShieldAlert } from 'lucide-react';

import { api } from '../../lib/api/client';
import { cn } from '../../lib/cn';
import { isoDate, money, pct, qty } from '../../lib/format';
import {
  Badge,
  Button,
  Card,
  CardHeader,
  EmptyState,
  ErrorState,
  Field,
  Input,
  LoadingBlock,
} from '../../components/ui/primitives';
import { signInErrorMessage } from '../auth/errors';
import {
  type ApiNearExpiryReport,
  type NearExpiryItem,
  type NearExpirySettings,
  parseWholeNumber,
  toNearExpiryReport,
  totalProvision,
} from './stock-data';

const SETTING_FIELDS = [
  ['near_expiry_review_days', 'reviewDays'],
  ['pharmacy_shelf_days', 'shelfDays'],
  ['demand_lookback_days', 'lookbackDays'],
] as const;

/**
 * The three figures the check needs. None has a default: how far ahead to
 * look, how long a pharmacy needs on the shelf and how much history to
 * trust are the house's to decide, so a blank field stays blank.
 */
function SettingsCard({ settings }: { settings: NearExpirySettings }) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const initial = (value: number | null) => (value === null ? '' : String(value));
  const [values, setValues] = useState<Record<string, string>>({});
  const [failure, setFailure] = useState<string | null>(null);

  useEffect(() => {
    setValues({
      near_expiry_review_days: initial(settings.reviewDays),
      pharmacy_shelf_days: initial(settings.shelfDays),
      demand_lookback_days: initial(settings.lookbackDays),
    });
  }, [settings]);

  const parsed = Object.fromEntries(
    SETTING_FIELDS.map(([key]) => [key, parseWholeNumber(values[key] ?? '')]),
  );
  const invalid = Object.values(parsed).some((value) => value === 'invalid');

  const save = useMutation({
    mutationFn: () => api.patch('/api/v1/inventory/near-expiry/settings', parsed),
    onSuccess: async () => {
      setFailure(null);
      await queryClient.invalidateQueries({ queryKey: ['near-expiry'] });
    },
    onError: (error) => setFailure(signInErrorMessage(error, t)),
  });

  return (
    <Card>
      <CardHeader title={t('stock.settings_title')} hint={t('stock.settings_hint')} />
      <form
        className="grid gap-4 p-4 sm:grid-cols-3"
        onSubmit={(event) => {
          event.preventDefault();
          if (!invalid) save.mutate();
        }}
      >
        {SETTING_FIELDS.map(([key]) => (
          <Field
            key={key}
            label={t(`stock.setting_${key}`)}
            error={parsed[key] === 'invalid' ? t('stock.whole_number') : undefined}
          >
            <Input
              inputMode="numeric"
              dir="ltr"
              className="tabular-nums"
              value={values[key] ?? ''}
              placeholder={t('stock.not_set')}
              onChange={(event) => setValues({ ...values, [key]: event.target.value })}
            />
          </Field>
        ))}
        <div className="flex items-center gap-3 sm:col-span-3">
          <Button type="submit" size="sm" loading={save.isPending} disabled={invalid}>
            {t('common.save')}
          </Button>
          {failure ? (
            <p role="alert" dir="auto" className="text-xs text-danger-700">
              {failure}
            </p>
          ) : null}
        </div>
      </form>
    </Card>
  );
}

function DiscountCell({ item, currency }: { item: NearExpiryItem; currency: string }) {
  const { t } = useTranslation();
  if (item.discountPrice === null) {
    return (
      <span className="text-[0.6875rem] text-ink-400">
        {t(`stock.discount_${item.discountUnavailable ?? 'no_price'}`)}
      </span>
    );
  }
  return (
    <span className="tabular-nums">
      <bdi className="font-medium text-ink-900">{money(item.discountPrice, currency)}</bdi>
      <span className="ms-1.5 text-[0.6875rem] text-ink-500">
        −<bdi>{pct(item.discountRate ?? 0)}</bdi>
      </span>
      {item.discountFloored ? (
        <span className="ms-1.5 text-[0.625rem] text-ink-400">{t('stock.floored')}</span>
      ) : null}
    </span>
  );
}

export function NearExpiryPage() {
  const { t } = useTranslation();
  const report = useQuery({
    queryKey: ['near-expiry'],
    queryFn: async () =>
      toNearExpiryReport(
        (await api.get('/api/v1/inventory/near-expiry')) as unknown as ApiNearExpiryReport,
      ),
  });

  if (report.isPending) return <LoadingBlock label={t('common.loading')} />;
  if (report.isError) {
    return (
      <Card>
        <ErrorState
          title={t('common.error_title')}
          message={signInErrorMessage(report.error, t)}
          onRetry={() => void report.refetch()}
          retryLabel={t('common.retry')}
        />
      </Card>
    );
  }

  const { configured, settings, items, currency, evaluatedOn } = report.data;
  const provision = totalProvision(items);

  return (
    <div className="space-y-4">
      {!configured ? (
        <p
          role="status"
          className="flex items-start gap-2 rounded-(--radius-card) bg-warn-100 px-4 py-3 text-xs text-warn-700"
        >
          <ShieldAlert className="mt-px size-4 shrink-0" aria-hidden />
          {t('stock.not_configured')}
        </p>
      ) : null}

      <SettingsCard settings={settings} />

      {configured ? (
        <Card className="overflow-hidden">
          <CardHeader
            title={t('stock.at_risk_title', { count: items.length })}
            hint={t('stock.evaluated_on', { date: isoDate(evaluatedOn) })}
            action={
              provision !== null ? (
                <div className="text-end">
                  <p className="text-[0.6875rem] text-ink-500">{t('stock.provision')}</p>
                  <p className="text-sm font-semibold text-sev-critical tabular-nums">
                    <bdi>{money(provision, currency)}</bdi>
                  </p>
                </div>
              ) : null
            }
          />
          {items.length === 0 ? (
            <EmptyState title={t('stock.none_at_risk')} />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[56rem]">
                <thead>
                  <tr className="border-b border-ink-100 text-[0.6875rem] text-ink-500">
                    <th className="px-4 py-2 text-start font-medium">{t('stock.col_product')}</th>
                    <th className="px-3 py-2 text-start font-medium">{t('stock.col_expiry')}</th>
                    <th className="px-3 py-2 text-end font-medium">{t('stock.col_on_hand')}</th>
                    <th className="px-3 py-2 text-end font-medium">{t('stock.col_forecast')}</th>
                    <th className="px-3 py-2 text-end font-medium">{t('stock.col_at_risk')}</th>
                    <th className="px-3 py-2 text-start font-medium">{t('stock.col_options')}</th>
                    <th className="px-4 py-2 text-end font-medium">{t('stock.col_discount')}</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-ink-100 text-xs">
                  {items.map((item) => (
                    <tr key={`${item.batchId}-${item.warehouseCode}`}>
                      <td className="px-4 py-2.5">
                        <p className="font-medium text-ink-900" dir="auto">
                          {item.productName}
                        </p>
                        <p className="text-[0.6875rem] text-ink-500" dir="ltr">
                          {item.batchNumber} · {item.warehouseCode}
                        </p>
                      </td>
                      <td className="px-3 py-2.5">
                        <span className="flex items-center gap-1.5 tabular-nums">
                          <CalendarClock className="size-3.5 text-ink-400" aria-hidden />
                          <bdi>{isoDate(item.expiryDate)}</bdi>
                        </span>
                        <Badge tone={item.daysToExpiry <= 30 ? 'danger' : 'warn'} className="mt-1">
                          {t('stock.days_left', { count: item.daysToExpiry })}
                        </Badge>
                      </td>
                      <td className="px-3 py-2.5 text-end tabular-nums">
                        <bdi>{qty(item.onHand)}</bdi>
                      </td>
                      <td className="px-3 py-2.5 text-end text-ink-500 tabular-nums">
                        <bdi>{qty(item.forecast)}</bdi>
                      </td>
                      <td className="px-3 py-2.5 text-end font-semibold text-sev-critical tabular-nums">
                        <bdi>{qty(item.atRisk)}</bdi>
                      </td>
                      <td className="px-3 py-2.5 text-ink-600">
                        {item.transfers.length > 0 ? (
                          <p className="flex items-center gap-1.5">
                            <ArrowRightLeft className="size-3.5 text-brand-600" aria-hidden />
                            {item.transfers.map((transfer) => (
                              <span key={transfer.warehouseCode} dir="ltr">
                                {transfer.warehouseCode} <bdi>{qty(transfer.quantity)}</bdi>
                              </span>
                            ))}
                          </p>
                        ) : null}
                        {item.targets.length > 0 ? (
                          <p className="mt-0.5 truncate" dir="auto">
                            {t('stock.offer_to')} {item.targets.slice(0, 3).join(', ')}
                          </p>
                        ) : null}
                        {item.transfers.length === 0 && item.targets.length === 0 ? (
                          <span className="text-ink-400">{t('common.none')}</span>
                        ) : null}
                      </td>
                      <td className={cn('px-4 py-2.5 text-end')}>
                        <DiscountCell item={item} currency={currency} />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <p className="border-t border-ink-100 px-4 py-2.5 text-[0.6875rem] text-ink-500">
            {t('stock.not_checked_note')}
          </p>
        </Card>
      ) : null}
    </div>
  );
}
