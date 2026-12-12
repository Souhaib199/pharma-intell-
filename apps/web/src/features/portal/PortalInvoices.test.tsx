// @vitest-environment jsdom
/**
 * The pharmacy's invoices tab, rendered whole in every language against
 * answers shaped like the server's. It cannot judge how the tab looks; it
 * catches the tab that crashes, the late invoice that is not marked and the
 * label that shows its translation key instead of words.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';

import i18n, { applyLanguage, type Language } from '../../lib/i18n';
import { money } from '../../lib/format';
import { PortalApp } from './PortalApp';

const FINANCE = {
  currency_code: 'DZD',
  outstanding: '1400.00',
  overdue: '1000.00',
  unpaid_invoice_count: 2,
  overdue_invoice_count: 1,
};

const LATE = {
  id: 'late',
  invoice_number: 'FAC-0001',
  order_number: 'CMD-0001',
  status: 'issued',
  currency_code: 'DZD',
  grand_total: '1000.00',
  amount_paid: '0.00',
  outstanding: '1000.00',
  issue_date: '2026-01-01',
  due_date: '2026-02-15',
  lines: [
    {
      product_code: 'TEST-001',
      product_name: 'Produit test',
      quantity: 10,
      unit_price: '100.00',
      line_total: '1000.00',
    },
  ],
  payments: [],
};

const PART = {
  ...LATE,
  id: 'part',
  invoice_number: 'FAC-0002',
  order_number: 'CMD-0002',
  status: 'partially_paid',
  grand_total: '600.00',
  amount_paid: '200.00',
  outstanding: '400.00',
  issue_date: '2026-01-10',
  due_date: '2999-12-31',
  payments: [{ payment_number: 'PAY-0001', amount: '200.00', created_at: '2026-01-20T10:00:00Z' }],
};

function json(body: unknown) {
  return new Response(JSON.stringify(body), { headers: { 'Content-Type': 'application/json' } });
}

function answer(url: string) {
  const path = url.split('?')[0];
  if (path.endsWith('/portal/account/finance')) return json(FINANCE);
  if (path.endsWith('/portal/invoices')) {
    return json({ items: [PART, LATE], page: 1, page_size: 50, total: 2 });
  }
  return json({ items: [], page: 1, page_size: 25, total: 0 });
}

beforeEach(() => {
  vi.stubGlobal(
    'fetch',
    vi.fn((url: string) => Promise.resolve(answer(url))),
  );
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const LANGS: Language[] = ['ar', 'fr', 'en'];

describe.each(LANGS)('portal invoices in %s', (lang) => {
  it('shows what is owed, the late invoice first, and its details on request', async () => {
    applyLanguage(lang);
    await act(() => i18n.changeLanguage(lang));
    const t = i18n.t.bind(i18n);
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={client}>
        <PortalApp tab="invoices" />
      </QueryClientProvider>,
    );

    expect(await screen.findByText('FAC-0001')).toBeTruthy();
    expect(document.body.textContent).toContain(money(FINANCE.outstanding));

    const numbers = screen.getAllByText(/^FAC-000\d$/).map((node) => node.textContent);
    expect(numbers).toEqual(['FAC-0001', 'FAC-0002']);
    expect(screen.getByText(t('portal.inv_state_overdue'))).toBeTruthy();
    expect(screen.getByText(t('portal.inv_state_part_paid'))).toBeTruthy();

    const [first, second] = screen.getAllByRole('button', { name: t('portal.inv_details_show') });
    fireEvent.click(first);
    expect(screen.getByText('Produit test')).toBeTruthy();
    expect(screen.getByText(t('portal.inv_no_payments'))).toBeTruthy();
    fireEvent.click(second);
    expect(screen.getByText('PAY-0001')).toBeTruthy();

    const text = document.body.textContent ?? '';
    expect(text.match(/\b(portal|common)\.[a-z_]+\b/g) ?? []).toEqual([]);
  });
});
