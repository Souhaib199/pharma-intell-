import { useQuery } from '@tanstack/react-query';

import { api } from '../../lib/api/client';
import type { ComboOption } from '../../components/ui/Combobox';

export type Depot = { id: string; code: string; name: string };

type ApiWarehouse = { id: string; warehouse_code: string; name: string; status: string };

/** The house's depots, for pickers. A house has a handful, so one page is all of them. */
export function useDepots() {
  return useQuery({
    queryKey: ['warehouses', 'active'],
    staleTime: 5 * 60_000,
    queryFn: async () => {
      const page = (await api.getAt<{ items: ApiWarehouse[] }>('/api/v1/warehouses', {
        page_size: 100,
      })) ?? { items: [] };
      return page.items
        .filter((warehouse) => warehouse.status === 'active')
        .map((warehouse) => ({
          id: warehouse.id,
          code: warehouse.warehouse_code,
          name: warehouse.name,
        })) satisfies Depot[];
    },
  });
}

type ApiProduct = { id: string; product_code: string; commercial_name: string };

/** Products by code or name, for a combobox. */
export async function searchProducts(query: string): Promise<ComboOption[]> {
  const page = await api.getAt<{ items: ApiProduct[] }>('/api/v1/products', {
    search: query.trim() || undefined,
    status: 'active',
    page_size: 20,
  });
  return page.items.map((product) => ({
    value: product.id,
    label: product.commercial_name,
    hint: product.product_code,
  }));
}
