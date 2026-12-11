import { useTranslation } from 'react-i18next';
import { useQuery } from '@tanstack/react-query';

import { api } from '../../lib/api/client';
import { Field, Input } from '../../components/ui/primitives';
import type { Page } from '../admin/admin-data';
import {
  type ApiManufacturer,
  CATEGORIES,
  type Category,
  DOSAGE_FORMS,
  type DosageForm,
  PRODUCT_STATUSES,
  type ProductDraft,
  type ProductStatus,
  STORAGE_CLASSES,
  type StorageClass,
  countryValid,
  gtinValid,
  productCodeValid,
  shelfDaysValid,
} from './product-data';

export const SELECT =
  'h-9 w-full rounded-lg bg-white px-3 text-sm text-ink-900 ring-1 ring-ink-200 ' +
  'focus:ring-2 focus:ring-brand-600 focus:outline-none';

export function useManufacturers() {
  return useQuery({
    queryKey: ['manufacturers'],
    queryFn: () =>
      api.getAt<Page<ApiManufacturer>>('/api/v1/manufacturers', { page: 1, page_size: 100 }),
    staleTime: 60_000,
  });
}

/**
 * Every field of a product. The code is asked for only when the product is
 * new: the server keeps it fixed afterwards. Status and shelf time are asked
 * for only when editing, and shelf time only from someone who runs the stock.
 */
export function ProductFields({
  draft,
  set,
  mode,
  withShelfDays,
}: {
  draft: ProductDraft;
  set: (change: Partial<ProductDraft>) => void;
  mode: 'add' | 'edit';
  withShelfDays: boolean;
}) {
  const { t } = useTranslation();
  const manufacturers = useManufacturers();
  const makers = [...(manufacturers.data?.items ?? [])].sort((a, b) =>
    a.name.localeCompare(b.name),
  );

  return (
    <>
      {mode === 'add' ? (
        <Field
          label={t('products.code')}
          required
          error={
            draft.code.trim() !== '' && !productCodeValid(draft.code)
              ? t('products.code_wrong')
              : undefined
          }
        >
          <Input
            dir="ltr"
            value={draft.code}
            onChange={(e) => set({ code: e.target.value.toUpperCase() })}
          />
        </Field>
      ) : null}
      <Field label={t('products.name')} required>
        <Input dir="auto" value={draft.name} onChange={(e) => set({ name: e.target.value })} />
      </Field>
      <Field label={t('products.generic')}>
        <Input
          dir="auto"
          value={draft.generic}
          onChange={(e) => set({ generic: e.target.value })}
        />
      </Field>
      <Field label={t('products.category')}>
        <select
          className={SELECT}
          value={draft.category}
          onChange={(e) => set({ category: e.target.value as Category })}
        >
          {CATEGORIES.map((value) => (
            <option key={value} value={value}>
              {t(`products.category_${value}`)}
            </option>
          ))}
        </select>
      </Field>
      <Field label={t('products.strength')}>
        <Input
          dir="auto"
          value={draft.strength}
          onChange={(e) => set({ strength: e.target.value })}
        />
      </Field>
      <Field label={t('products.form')}>
        <select
          className={SELECT}
          value={draft.form}
          onChange={(e) => set({ form: e.target.value as DosageForm | '' })}
        >
          <option value="">{t('products.form_none')}</option>
          {DOSAGE_FORMS.map((value) => (
            <option key={value} value={value}>
              {t(`filter.form_${value}`)}
            </option>
          ))}
        </select>
      </Field>
      <Field label={t('products.presentation')}>
        <Input
          dir="auto"
          value={draft.presentation}
          onChange={(e) => set({ presentation: e.target.value })}
        />
      </Field>
      <Field label={t('products.manufacturer')}>
        <select
          className={SELECT}
          value={draft.manufacturerId}
          onChange={(e) => set({ manufacturerId: e.target.value })}
        >
          <option value="">{t('products.manufacturer_none')}</option>
          {makers.map((maker) => (
            <option key={maker.id} value={maker.id}>
              {maker.name}
            </option>
          ))}
        </select>
      </Field>
      <Field
        label={t('products.country')}
        error={countryValid(draft.country) ? undefined : t('products.country_wrong')}
      >
        <Input
          dir="ltr"
          maxLength={2}
          value={draft.country}
          onChange={(e) => set({ country: e.target.value.toUpperCase() })}
        />
      </Field>
      <Field
        label={t('products.gtin')}
        error={gtinValid(draft.gtin) ? undefined : t('products.gtin_wrong')}
      >
        <Input
          dir="ltr"
          inputMode="numeric"
          value={draft.gtin}
          onChange={(e) => set({ gtin: e.target.value.replace(/\s/g, '') })}
        />
      </Field>
      <Field label={t('products.registration')}>
        <Input
          dir="ltr"
          value={draft.registration}
          onChange={(e) => set({ registration: e.target.value })}
        />
      </Field>
      <Field label={t('products.storage')}>
        <select
          className={SELECT}
          value={draft.storage}
          onChange={(e) => set({ storage: e.target.value as StorageClass })}
        >
          {STORAGE_CLASSES.map((value) => (
            <option key={value} value={value}>
              {t(`products.storage_${value}`)}
            </option>
          ))}
        </select>
      </Field>
      {mode === 'edit' ? (
        <Field label={t('products.status')}>
          <select
            className={SELECT}
            value={draft.status}
            onChange={(e) => set({ status: e.target.value as ProductStatus })}
          >
            {PRODUCT_STATUSES.map((value) => (
              <option key={value} value={value}>
                {t(`products.status_${value}`)}
              </option>
            ))}
          </select>
        </Field>
      ) : null}
      {mode === 'edit' && withShelfDays ? (
        <Field
          label={t('products.shelf_days')}
          error={shelfDaysValid(draft.shelfDays) ? undefined : t('products.shelf_days_wrong')}
        >
          <Input
            dir="ltr"
            inputMode="numeric"
            placeholder={t('products.shelf_days_default')}
            value={draft.shelfDays}
            onChange={(e) => set({ shelfDays: e.target.value })}
          />
        </Field>
      ) : null}
    </>
  );
}
