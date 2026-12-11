import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Trash2 } from 'lucide-react';

import { api } from '../../lib/api/client';
import { qty } from '../../lib/format';
import { Combobox, type ComboOption } from '../../components/ui/Combobox';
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
import { searchProducts, useDepots } from './lookups';
import { type ReorderRow, parseWholeNumber, toReorderRows } from './stock-data';

const SELECT =
  'h-9 w-full rounded-lg bg-white px-3 text-sm text-ink-900 ring-1 ring-ink-200 ' +
  'focus:ring-2 focus:ring-brand-600 focus:outline-none';

/**
 * Set or change one product's level in one depot. Setting it again for the
 * same pair replaces the old figures, so there is no separate edit form.
 */
function SetPointForm({ editing }: { editing: ReorderRow | null }) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const depots = useDepots();
  const [product, setProduct] = useState<ComboOption | null>(null);
  const [depotId, setDepotId] = useState('');
  const [point, setPoint] = useState('');
  const [quantity, setQuantity] = useState('');
  const [failure, setFailure] = useState<string | null>(null);
  const [seen, setSeen] = useState<string | null>(null);

  // Picking a row to edit fills the form once; typing afterwards is the
  // person's own and is not overwritten on the next render.
  if (editing && editing.id !== seen) {
    setSeen(editing.id);
    setProduct({ value: editing.productId, label: editing.productName, hint: editing.productCode });
    setDepotId(editing.warehouseId);
    setPoint(String(editing.reorderPoint));
    setQuantity(editing.reorderQuantity === null ? '' : String(editing.reorderQuantity));
  }

  const pointValue = parseWholeNumber(point);
  const quantityValue = parseWholeNumber(quantity);
  const ready =
    product !== null &&
    depotId !== '' &&
    typeof pointValue === 'number' &&
    quantityValue !== 'invalid' &&
    quantityValue !== 0;

  const save = useMutation({
    mutationFn: () =>
      api.put('/api/v1/inventory/reorder-points', {
        product_id: product?.value,
        warehouse_id: depotId,
        reorder_point: pointValue,
        reorder_quantity: quantityValue,
      }),
    onSuccess: async () => {
      setFailure(null);
      setProduct(null);
      setPoint('');
      setQuantity('');
      setSeen(null);
      await queryClient.invalidateQueries({ queryKey: ['reorder-points'] });
    },
    onError: (error) => setFailure(signInErrorMessage(error, t)),
  });

  return (
    <Card>
      <CardHeader title={t('stock.set_point_title')} hint={t('stock.set_point_hint')} />
      <form
        className="grid gap-4 p-4 sm:grid-cols-2 lg:grid-cols-4"
        onSubmit={(event) => {
          event.preventDefault();
          if (ready) save.mutate();
        }}
      >
        <Field label={t('stock.col_product')} required>
          <Combobox
            value={product}
            onChange={setProduct}
            onSearch={searchProducts}
            placeholder={t('common.search')}
            emptyLabel={t('common.empty_title')}
          />
        </Field>
        <Field label={t('stock.col_depot')} required>
          <select
            className={SELECT}
            value={depotId}
            onChange={(event) => setDepotId(event.target.value)}
          >
            <option value="">{t('stock.choose')}</option>
            {(depots.data ?? []).map((depot) => (
              <option key={depot.id} value={depot.id}>
                {depot.code} · {depot.name}
              </option>
            ))}
          </select>
        </Field>
        <Field
          label={t('stock.col_point')}
          required
          error={pointValue === 'invalid' ? t('stock.whole_number') : undefined}
        >
          <Input
            inputMode="numeric"
            dir="ltr"
            className="tabular-nums"
            value={point}
            onChange={(event) => setPoint(event.target.value)}
          />
        </Field>
        <Field
          label={t('stock.col_quantity')}
          error={
            quantityValue === 'invalid' || quantityValue === 0
              ? t('stock.positive_number')
              : undefined
          }
        >
          <Input
            inputMode="numeric"
            dir="ltr"
            className="tabular-nums"
            value={quantity}
            placeholder={t('stock.optional')}
            onChange={(event) => setQuantity(event.target.value)}
          />
        </Field>
        <div className="flex items-center gap-3 sm:col-span-2 lg:col-span-4">
          <Button type="submit" size="sm" loading={save.isPending} disabled={!ready}>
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

export function ReorderPointsPage() {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [editing, setEditing] = useState<ReorderRow | null>(null);
  const points = useQuery({
    queryKey: ['reorder-points'],
    queryFn: async () =>
      toReorderRows(
        (await api.get('/api/v1/inventory/reorder-points')) as unknown as Parameters<
          typeof toReorderRows
        >[0],
      ),
  });

  const remove = useMutation({
    mutationFn: (id: string) => api.remove(`/api/v1/inventory/reorder-points/${id}`),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['reorder-points'] }),
  });

  const rows = points.data ?? [];
  const breached = rows.filter((row) => row.breached).length;

  return (
    <div className="space-y-4">
      <SetPointForm editing={editing} />
      <Card className="overflow-hidden">
        <CardHeader
          title={t('stock.points_title')}
          hint={breached > 0 ? t('stock.breached_count', { count: breached }) : undefined}
        />
        {points.isPending ? (
          <LoadingBlock label={t('common.loading')} />
        ) : points.isError ? (
          <ErrorState
            title={t('common.error_title')}
            message={signInErrorMessage(points.error, t)}
            onRetry={() => void points.refetch()}
            retryLabel={t('common.retry')}
          />
        ) : rows.length === 0 ? (
          <EmptyState title={t('stock.no_points')} hint={t('stock.no_points_hint')} />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[44rem]">
              <thead>
                <tr className="border-b border-ink-100 text-[0.6875rem] text-ink-500">
                  <th className="px-4 py-2 text-start font-medium">{t('stock.col_product')}</th>
                  <th className="px-3 py-2 text-start font-medium">{t('stock.col_depot')}</th>
                  <th className="px-3 py-2 text-end font-medium">{t('stock.col_available')}</th>
                  <th className="px-3 py-2 text-end font-medium">{t('stock.col_point')}</th>
                  <th className="px-3 py-2 text-end font-medium">{t('stock.col_quantity')}</th>
                  <th className="px-3 py-2 text-end font-medium">{t('stock.col_on_order')}</th>
                  <th className="px-4 py-2" />
                </tr>
              </thead>
              <tbody className="divide-y divide-ink-100 text-xs">
                {rows.map((row) => (
                  <tr key={row.id}>
                    <td className="px-4 py-2.5">
                      <button
                        type="button"
                        onClick={() => setEditing(row)}
                        className="text-start font-medium text-ink-900 hover:text-brand-700"
                        dir="auto"
                      >
                        {row.productName}
                      </button>
                      <p className="text-[0.6875rem] text-ink-500" dir="ltr">
                        {row.productCode}
                      </p>
                    </td>
                    <td className="px-3 py-2.5" dir="ltr">
                      {row.warehouseCode}
                    </td>
                    <td className="px-3 py-2.5 text-end tabular-nums">
                      <span className="inline-flex items-center gap-1.5">
                        {row.breached ? <Badge tone="danger">{t('stock.below')}</Badge> : null}
                        <bdi className={row.breached ? 'font-semibold text-danger-700' : ''}>
                          {qty(row.available)}
                        </bdi>
                      </span>
                    </td>
                    <td className="px-3 py-2.5 text-end tabular-nums">
                      <bdi>{qty(row.reorderPoint)}</bdi>
                    </td>
                    <td className="px-3 py-2.5 text-end text-ink-500 tabular-nums">
                      {row.reorderQuantity === null ? '—' : <bdi>{qty(row.reorderQuantity)}</bdi>}
                    </td>
                    <td className="px-3 py-2.5 text-end text-ink-500 tabular-nums">
                      <bdi>{qty(row.onOrder)}</bdi>
                    </td>
                    <td className="px-4 py-2.5 text-end">
                      <button
                        type="button"
                        onClick={() => remove.mutate(row.id)}
                        disabled={remove.isPending}
                        title={t('stock.remove_point')}
                        aria-label={t('stock.remove_point')}
                        className="grid size-7 place-items-center rounded-md text-ink-400 hover:bg-danger-100 hover:text-danger-700"
                      >
                        <Trash2 className="size-3.5" aria-hidden />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <p className="border-t border-ink-100 px-4 py-2.5 text-[0.6875rem] text-ink-500">
          {t('stock.on_order_note')}
        </p>
      </Card>
    </div>
  );
}
