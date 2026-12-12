// @vitest-environment jsdom
/**
 * The settings screens, rendered whole: shell, menu and page, in every
 * language, against answers shaped like the server's. This cannot judge how
 * a screen looks; it catches the screen that crashes, the button that is
 * missing and the label that shows its translation key instead of words.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router-dom';

import i18n, { applyLanguage, type Language } from '../lib/i18n';
import { AuthProvider } from '../features/auth/AuthProvider';
import { AppRoutes } from './routes';

const TENANT = '00000000-0000-0000-0000-000000000001';
const ME = {
  id: '00000000-0000-0000-0000-0000000000aa',
  tenant_id: TENANT,
  email: 'admin@example.test',
  first_name: 'Demo',
  last_name: 'Admin',
  is_active: true,
  permissions: [
    'users.read',
    'users.manage',
    'roles.read',
    'warehouses.read',
    'warehouses.manage',
    'audit.read',
    'tenant.read',
    'products.read',
    'products.manage',
    'inventory.read',
    'inventory.manage',
    'quality.read',
    'quality.manage',
    'quality.release',
    'pharmacies.read',
    'pharmacies.manage',
    'suppliers.read',
    'suppliers.manage',
    'finance.credit_control.read',
    'finance.credit_control.terms',
    'portal.access.manage',
    'orders.read',
    'orders.manage',
    'invoices.read',
    'invoices.manage',
    'payments.read',
    'payments.manage',
    'receivables.read',
    'pricing.read',
    'pricing.manage',
    'purchasing.read',
    'purchasing.manage',
    'purchasing.approve',
    'purchasing.delete',
  ],
  csrf_token: 'token-from-the-session',
};
const DEPOT = {
  id: '00000000-0000-0000-0000-0000000000d1',
  tenant_id: TENANT,
  warehouse_code: 'ALG-01',
  name: 'Dépôt Alger',
  status: 'active',
  country_code: 'DZ',
  region_code: null,
  city: null,
  address: null,
  location_count: 1,
  created_at: '2026-12-11T08:00:00Z',
  updated_at: '2026-12-11T08:00:00Z',
};
const LOCATION = {
  id: '00000000-0000-0000-0000-0000000000e1',
  tenant_id: TENANT,
  warehouse_id: DEPOT.id,
  location_code: 'COLD-A1',
  name: 'Chambre froide',
  location_type: 'storage',
  temperature_class: 'refrigerated',
  secure: false,
  status: 'active',
  created_at: '2026-12-11T08:00:00Z',
  updated_at: '2026-12-11T08:00:00Z',
};
const EVENT = {
  id: '00000000-0000-0000-0000-0000000000f1',
  tenant_id: TENANT,
  actor_user_id: ME.id,
  action_code: 'user.mfa_enabled',
  target_type: 'user',
  target_id: ME.id,
  request_id: 'r',
  occurred_at: '2026-12-11T09:30:00Z',
  metadata: {},
};
const PRODUCT = {
  id: '00000000-0000-0000-0000-0000000000c1',
  tenant_id: TENANT,
  product_code: 'AMOX-500',
  commercial_name: 'Amoxil',
  generic_name: 'Amoxicilline',
  category: 'medicine',
  strength: '500 mg',
  dosage_form: 'capsule',
  presentation: 'Boîte de 12',
  manufacturer_id: null,
  manufacturer_name: null,
  country_of_manufacture: 'DZ',
  barcode_gtin: '6130000000001',
  registration_reference: null,
  storage_class: 'refrigerated',
  status: 'active',
  pharmacy_shelf_days: null,
  supplier_count: 1,
  stock_units: 300,
  available_units: 240,
  created_at: '2026-12-11T08:00:00Z',
  updated_at: '2026-12-11T08:00:00Z',
};
const STOCK_ROW = {
  tenant_id: TENANT,
  location_id: LOCATION.id,
  warehouse_id: DEPOT.id,
  product_id: PRODUCT.id,
  batch_id: '00000000-0000-0000-0000-0000000000b1',
  warehouse_code: 'ALG-01',
  warehouse_name: 'Dépôt Alger',
  location_code: 'COLD-A1',
  location_name: 'Chambre froide',
  product_code: PRODUCT.product_code,
  product_name: PRODUCT.commercial_name,
  batch_number: 'LOT-4471',
  expiry_date: '2027-03-31',
  quantity: 300,
  available_quantity: 240,
  status: 'available',
  quality_status: 'released',
  expiry_days: 110,
  expiry_bucket: 'over_90_days',
};
const LOT = {
  id: '00000000-0000-0000-0000-0000000000d1',
  tenant_id: TENANT,
  product_id: '00000000-0000-0000-0000-0000000000c1',
  product_code: 'AMOX-500',
  product_name: 'Amoxil',
  batch_number: 'LOT-4471',
  expiry_date: '2027-03-31',
  quantity: 40,
  quality_status: 'under_review',
  inspection_status: 'pending',
  inspection_count: 1,
  certificate_count: 0,
  supplier_name: null,
  created_at: '2026-12-11T08:00:00Z',
  updated_at: '2026-12-11T08:00:00Z',
  storage_class: 'ambient',
  inspections: [
    {
      id: '00000000-0000-0000-0000-0000000000e1',
      test_type: 'appearance',
      status: 'pending',
      laboratory_reference: null,
      test_date: '2026-12-11',
      result_summary: null,
    },
  ],
  certificates: [],
  placements: [
    {
      location_id: LOCATION.id,
      location_code: 'A-01',
      location_name: 'Rayonnage A',
      quantity: 40,
      available_quantity: 0,
      sellable_after_release: true,
      failures: [],
    },
  ],
  units_sellable_after_release: 40,
  units_held_after_release: 0,
};
const PHARMACY = {
  id: '00000000-0000-0000-0000-0000000000f1',
  tenant_id: TENANT,
  customer_code: 'TEST-PH-01',
  legal_name: 'TEST Pharmacie du Centre',
  trade_name: null,
  status: 'active',
  region_code: '16',
  region_name: 'Alger',
  locality: 'Bab Ezzouar',
  postal_address: null,
  business_phone: '0000 00 00 00',
  business_email: null,
  legal_form: null,
  register_number: null,
  tax_id: null,
  statistical_id: null,
  taxation_article: null,
  pharmacist_licence_number: null,
  created_at: '2026-12-11T08:00:00Z',
  updated_at: '2026-12-11T08:00:00Z',
};
const SUPPLIER = {
  id: '00000000-0000-0000-0000-0000000000f2',
  tenant_id: TENANT,
  supplier_code: 'TEST-SUP-01',
  legal_name: 'TEST Laboratoire',
  display_name: null,
  status: 'active',
  country_code: 'DZ',
  business_phone: null,
  business_email: null,
  address: null,
  created_at: '2026-12-11T08:00:00Z',
  updated_at: '2026-12-11T08:00:00Z',
};
const INVITATION = {
  id: '00000000-0000-0000-0000-0000000000f3',
  email: 'buyer@example.test',
  role: 'buyer',
  expires_at: '2026-12-18T08:00:00Z',
  accepted_at: null,
  revoked_at: null,
  created_at: '2026-12-11T08:00:00Z',
  invitation_url: 'http://localhost:5174/portal/activate?token=abc',
};
const POLICY = {
  basis: null,
  local_rate: null,
  imported_rate: null,
  bands: [],
  missing: ['basis'],
};
const PRICE_ROW = {
  product_id: PRODUCT.id,
  product_code: 'AMOX-500',
  product_name: 'Amoxil',
  category: 'medicine',
  origin: 'local',
  regulated: true,
  cost: '500.00',
  cost_source: 'typed',
  typed_cost: '500.00',
  currency_code: 'DZD',
  price: { id: 'p1', unit_price: '650.00', effective_from: '2026-12-01' },
  suggested_price: null,
  no_suggestion_because: 'basis',
  ceiling_rate: null,
  ceiling_price: null,
  over_ceiling: false,
};
const ORDER = {
  id: '00000000-0000-0000-0000-0000000000a9',
  pharmacy_id: PHARMACY.id,
  pharmacy_code: PHARMACY.customer_code,
  pharmacy_name: PHARMACY.legal_name,
  order_number: 'CMD-000123',
  status: 'confirmed',
  allocation_status: 'unallocated',
  currency_code: 'DZD',
  subtotal: '1950.00',
  grand_total: '1950.00',
  customer_reference: null,
  created_at: '2026-12-11T08:00:00Z',
  submitted_at: '2026-12-11T08:00:00Z',
  confirmed_at: '2026-12-11T08:00:00Z',
  lines: [],
};
const page = (items: unknown[]) => ({ items, page: 1, page_size: 100, total: items.length });

const ANSWERS: [RegExp, unknown][] = [
  [
    /\/v1\/orders\/credit$/,
    { pharmacy_id: PHARMACY.id, credit_limit: '1000.00', exposure: '0.00', on_hold: false },
  ],
  [/\/v1\/orders\/availability$/, { product_id: PRODUCT.id, released_usable: 2 }],
  [/\/v1\/orders\/[^/]+\/(submit|confirm)$/, ORDER],
  // One answer for both the list and the create, since the stub ignores the
  // method: a page of the confirmed order that also reads as the new draft.
  [/\/v1\/orders$/, { ...page([ORDER]), ...ORDER, status: 'draft' }],
  [/\/v1\/pricing\/policy$/, POLICY],
  [/\/v1\/pricing\/products\/[^/]+$/, PRICE_ROW],
  [/\/v1\/pricing\/products$/, page([PRICE_ROW])],
  [/\/admin\/users\/[^/]+\/mfa$/, { removed: true }],
  [/\/auth\/me$/, ME],
  [/\/auth\/mfa$/, { available: true, enabled: false, required: true, recovery_codes_left: 0 }],
  [
    /\/auth\/mfa\/enrolment$/,
    {
      secret: 'JBSWY3DPEHPK3PXP',
      otpauth_uri: 'otpauth://totp/MedixOS:admin%40example.test?secret=JBSWY3DPEHPK3PXP',
      recovery_codes: Array.from({ length: 10 }, (_, i) => `code-${i}`),
    },
  ],
  [/\/warehouses\/[^/]+\/locations/, page([LOCATION])],
  [/\/warehouses/, page([DEPOT])],
  [/\/admin\/audit-events/, page([EVENT])],
  [
    /\/admin\/users/,
    page([
      {
        id: ME.id,
        tenant_id: TENANT,
        email: ME.email,
        first_name: ME.first_name,
        last_name: ME.last_name,
        status: 'active',
        created_at: '2026-12-11T08:00:00Z',
        updated_at: '2026-12-11T08:00:00Z',
      },
      {
        id: '00000000-0000-0000-0000-0000000000bb',
        tenant_id: TENANT,
        email: 'pharmacist@example.test',
        first_name: 'Demo',
        last_name: 'Pharmacist',
        status: 'active',
        created_at: '2026-12-11T08:00:00Z',
        updated_at: '2026-12-11T08:00:00Z',
      },
    ]),
  ],
  [/\/admin\/roles/, page([])],
  [/\/portal-access\/invitations$/, INVITATION],
  [/\/portal-access$/, { invitations: [INVITATION], members: [] }],
  [
    /\/credit-control\/customers\/[^/]+\/terms$/,
    {
      payment_term_days: 45,
      grace_period_days: 10,
      payment_terms_enabled: true,
      source: 'tenant',
      credit_limit: null,
    },
  ],
  [/\/v1\/pharmacies\/[^/]+$/, PHARMACY],
  [/\/v1\/pharmacies$/, page([PHARMACY])],
  [/\/v1\/suppliers\/[^/]+\/products$/, [PRODUCT]],
  [/\/v1\/suppliers\/[^/]+$/, SUPPLIER],
  [/\/v1\/suppliers$/, page([SUPPLIER])],
  [
    /\/products\/[^/]+\/suppliers$/,
    [
      {
        supplier_id: 's1',
        supplier_code: 'SUP-01',
        supplier_name: 'Saidal',
        supplier_product_code: 'SA-778',
        is_preferred: true,
      },
    ],
  ],
  [/\/products\/[^/]+$/, PRODUCT],
  [/\/products$/, page([PRODUCT])],
  [/\/manufacturers$/, page([])],
  [/\/inventory\/near-expiry\/products\/[^/]+\/shelf-days$/, { pharmacy_shelf_days: 45 }],
  [/\/inventory$/, page([STOCK_ROW])],
  [/\/actions\/summary/, { open: 0, overdue: 0 }],
];

function answer(url: string): Response {
  const path = url.split('?')[0];
  const hit = ANSWERS.find(([pattern]) => pattern.test(path));
  return new Response(JSON.stringify(hit ? hit[1] : {}), {
    status: hit ? 200 : 404,
    headers: { 'Content-Type': 'application/json' },
  });
}

async function open(path: string, lang: Language) {
  applyLanguage(lang);
  await act(() => i18n.changeLanguage(lang));
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[path]}>
        <AuthProvider>
          <AppRoutes />
        </AuthProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

/** A translation key on screen means a label nobody wrote. */
function rawKeys(): string[] {
  const text = document.body.textContent ?? '';
  return (
    text.match(
      /\b(account|admin|audit|depots|auth|nav|common|products|filter|status|quality|parties|imports|pricing|desk|payments|purchasing)\.[a-z_]+\b/g,
    ) ?? []
  );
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

describe.each(LANGS)('settings screens in %s', (lang) => {
  const t = (key: string, options: Record<string, unknown> = {}) =>
    i18n.getFixedT(lang)(key, options);

  it('shows the depots with their locations', async () => {
    await open('/settings/depots', lang);
    expect(await screen.findByText('ALG-01')).toBeTruthy();
    fireEvent.click(
      screen.getByRole('button', { name: t('depots.locations_button', { count: 1 }) }),
    );
    expect(await screen.findByText('COLD-A1')).toBeTruthy();
    expect(rawKeys()).toEqual([]);
  });

  it('shows the audit log in words', async () => {
    await open('/settings/audit', lang);
    expect(
      await screen.findByText(`${t('audit.subject_user')} · ${t('audit.verb_mfa_enabled')}`),
    ).toBeTruthy();
    expect(rawKeys()).toEqual([]);
  });

  it('opens the account page from the name in the menu and walks through two-step set-up', async () => {
    await open('/settings/users', lang);
    await screen.findByText('admin@example.test');
    // Offered for the colleague only: on your own account it would sign you out.
    expect(screen.getAllByRole('button', { name: t('admin.mfa_reset') })).toHaveLength(1);
    fireEvent.click(screen.getAllByTitle(t('account.page_title'))[0]);
    expect(await screen.findByText(t('account.password_title'))).toBeTruthy();
    fireEvent.click(await screen.findByRole('button', { name: t('account.mfa_turn_on') }));
    expect(await screen.findByText('JBSW Y3DP EHPK 3PXP')).toBeTruthy();
    expect(screen.getByText('code-9')).toBeTruthy();
    expect(screen.getByRole('button', { name: t('account.mfa_confirm') })).toBeTruthy();
    // No CSRF cookie exists here, as on a site where the proxy dropped it:
    // the change still carries the token that came with the session.
    const enrol = (vi.mocked(fetch).mock.calls as [string, RequestInit][]).find(([url]) =>
      url.endsWith('/auth/mfa/enrolment'),
    );
    expect((enrol?.[1].headers as Record<string, string>)['X-CSRF-Token']).toBe(
      'token-from-the-session',
    );
    expect(rawKeys()).toEqual([]);
  });

  it('has a menu button for phones that opens the settings', async () => {
    await open('/settings/depots', lang);
    await screen.findByText('ALG-01');
    fireEvent.click(screen.getByRole('button', { name: t('nav.open_menu') }));
    await waitFor(() =>
      expect(screen.getAllByRole('link', { name: new RegExp(t('nav.audit')) }).length).toBe(2),
    );
  });

  it('lists the catalogue and opens a product with its stock and suppliers', async () => {
    await open('/products', lang);
    expect(await screen.findByText('Amoxil')).toBeTruthy();
    expect(screen.getByText(t('products.units', { n: '300' }))).toBeTruthy();
    fireEvent.click(screen.getByText('Amoxil'));
    expect(await screen.findByText('LOT-4471')).toBeTruthy();
    expect(screen.getByText(t('products.stock_title'))).toBeTruthy();
    expect(await screen.findByText('Saidal')).toBeTruthy();
    expect(screen.getByText(t('products.preferred'))).toBeTruthy();
    expect(rawKeys()).toEqual([]);
  });

  it('adds a product and sends only what was filled in', async () => {
    await open('/products', lang);
    fireEvent.click(await screen.findByRole('button', { name: t('products.add') }));
    fireEvent.change(screen.getByLabelText(new RegExp(t('products.code'))), {
      target: { value: 'para-500' },
    });
    fireEvent.change(screen.getByLabelText(new RegExp(t('products.name'))), {
      target: { value: 'Doliprane' },
    });
    const submit = screen
      .getAllByRole('button', { name: t('products.add') })
      .find((button) => (button as HTMLButtonElement).type === 'submit');
    fireEvent.click(submit!);
    await screen.findByText('LOT-4471');
    const [, init] = (vi.mocked(fetch).mock.calls as [string, RequestInit][]).find(
      ([url, request]) => url.endsWith('/api/v1/products') && request?.method === 'POST',
    )!;
    expect(JSON.parse(String(init.body))).toMatchObject({
      product_code: 'PARA-500',
      commercial_name: 'Doliprane',
      generic_name: null,
      storage_class: 'ambient',
    });
    expect(rawKeys()).toEqual([]);
  });

  it('lists the pharmacies and shows which cannot be invoiced yet', async () => {
    await open('/pharmacies', lang);
    expect(await screen.findByText('TEST Pharmacie du Centre')).toBeTruthy();
    const short = `${t('parties.nif_short')} + ${t('parties.rc_short')}`;
    expect(screen.getByText(t('parties.missing', { what: short }))).toBeTruthy();
    fireEvent.click(screen.getByText('TEST Pharmacie du Centre'));
    expect(await screen.findByText(t('parties.missing_hint', { what: short }))).toBeTruthy();
    expect(screen.getByText(t('parties.legal_title'))).toBeTruthy();
    fireEvent.click(screen.getByRole('tab', { name: t('parties.tab_credit') }));
    expect(await screen.findByText(t('parties.terms_company'))).toBeTruthy();
    expect(screen.getByText(t('parties.days', { count: 45 }))).toBeTruthy();
    expect(rawKeys()).toEqual([]);
  });

  it('adds a pharmacy with its legal numbers', async () => {
    await open('/pharmacies', lang);
    fireEvent.click(await screen.findByRole('button', { name: t('parties.add_pharmacy') }));
    fireEvent.change(screen.getByLabelText(new RegExp(t('parties.customer_code'))), {
      target: { value: 'test-ph-02' },
    });
    fireEvent.change(screen.getByLabelText(new RegExp(t('parties.legal_name'))), {
      target: { value: 'TEST Pharmacie Nouvelle' },
    });
    fireEvent.change(screen.getByLabelText(new RegExp(t('parties.nif').replace(/[()]/g, '.'))), {
      target: { value: ' 000000000000000 ' },
    });
    const submit = screen
      .getAllByRole('button', { name: t('parties.add_pharmacy') })
      .find((button) => (button as HTMLButtonElement).type === 'submit');
    fireEvent.click(submit!);
    await waitFor(() =>
      expect(
        (vi.mocked(fetch).mock.calls as [string, RequestInit][]).some(
          ([url, request]) => url.endsWith('/api/v1/pharmacies') && request?.method === 'POST',
        ),
      ).toBe(true),
    );
    const [, init] = (vi.mocked(fetch).mock.calls as [string, RequestInit][]).find(
      ([url, request]) => url.endsWith('/api/v1/pharmacies') && request?.method === 'POST',
    )!;
    expect(JSON.parse(String(init.body))).toEqual({
      customer_code: 'TEST-PH-02',
      legal_name: 'TEST Pharmacie Nouvelle',
      tax_id: '000000000000000',
    });
    expect(rawKeys()).toEqual([]);
  });

  it('invites someone to the portal and shows the link to copy', async () => {
    await open(`/pharmacies/${PHARMACY.id}`, lang);
    fireEvent.click(await screen.findByRole('tab', { name: t('parties.tab_portal') }));
    fireEvent.change(await screen.findByLabelText(new RegExp(t('parties.email'))), {
      target: { value: 'buyer@example.test' },
    });
    fireEvent.click(screen.getByRole('button', { name: t('parties.invite') }));
    expect(await screen.findByText(t('parties.invite_ready'))).toBeTruthy();
    // Built on the address the app is open at, not the server's setting.
    expect(screen.getByText(`${window.location.origin}/portal/activate?token=abc`)).toBeTruthy();
    expect(rawKeys()).toEqual([]);
  });

  it('lists the suppliers and opens one with its products', async () => {
    await open('/suppliers', lang);
    expect(await screen.findByText('TEST Laboratoire')).toBeTruthy();
    fireEvent.click(screen.getByText('TEST Laboratoire'));
    expect(await screen.findByText(t('parties.supplier_products'))).toBeTruthy();
    expect(await screen.findByText('Amoxil')).toBeTruthy();
    expect(rawKeys()).toEqual([]);
  });

  it('discontinues a product and sets its shelf time', async () => {
    await open(`/products/${PRODUCT.id}`, lang);
    fireEvent.click(await screen.findByRole('button', { name: t('admin.edit') }));
    fireEvent.change(screen.getByLabelText(t('products.status')), {
      target: { value: 'discontinued' },
    });
    expect(screen.getByText(t('products.discontinue_hint'))).toBeTruthy();
    fireEvent.change(screen.getByLabelText(t('products.shelf_days')), {
      target: { value: '45' },
    });
    fireEvent.click(screen.getByRole('button', { name: t('common.save') }));
    await waitFor(() =>
      expect(
        (vi.mocked(fetch).mock.calls as [string, RequestInit][]).some(([url]) =>
          url.endsWith('/shelf-days'),
        ),
      ).toBe(true),
    );
    const sent = (vi.mocked(fetch).mock.calls as [string, RequestInit][]).filter(
      ([, request]) => request?.method === 'PATCH' || request?.method === 'PUT',
    );
    expect(sent.map(([, request]) => JSON.parse(String(request.body)))).toEqual([
      { status: 'discontinued' },
      { pharmacy_shelf_days: 45 },
    ]);
  });

  it('records an inspection result, a new inspection and a certificate on a lot', async () => {
    const calls: [string, RequestInit | undefined][] = [];
    vi.stubGlobal(
      'fetch',
      vi.fn(async (url: string, init?: RequestInit) => {
        calls.push([url, init]);
        const path = url.split('?')[0];
        if (/\/quality\/batches$/.test(path)) {
          const waiting = url.includes('quality_status=under_review');
          return new Response(JSON.stringify(page(waiting ? [LOT] : [])), {
            headers: { 'Content-Type': 'application/json' },
          });
        }
        if (/\/quality\/batches\/[^/]+$/.test(path)) {
          return new Response(JSON.stringify(LOT), {
            headers: { 'Content-Type': 'application/json' },
          });
        }
        if (init?.method === 'POST' && /\/quality\//.test(path)) {
          return new Response(JSON.stringify({ id: 'x' }), {
            status: 201,
            headers: { 'Content-Type': 'application/json' },
          });
        }
        return answer(url);
      }),
    );
    const sent = (pattern: RegExp) =>
      calls.filter(([url, init]) => init?.method === 'POST' && pattern.test(url.split('?')[0]));

    await open('/quality', lang);
    fireEvent.click(await screen.findByRole('button', { name: t('quality.mark_passed') }));
    await waitFor(() => expect(sent(/\/inspections\/[^/]+\/complete$/)).toHaveLength(1));
    expect(JSON.parse(String(sent(/\/complete$/)[0][1]!.body))).toEqual({
      status: 'passed',
      result_summary: null,
    });

    fireEvent.click(screen.getByRole('button', { name: t('quality.add_inspection') }));
    const addButtons = screen.getAllByRole('button', { name: t('quality.add_inspection') });
    fireEvent.click(addButtons.find((button) => (button as HTMLButtonElement).type === 'submit')!);
    await waitFor(() => expect(sent(/\/batches\/[^/]+\/inspections$/)).toHaveLength(1));
    expect(JSON.parse(String(sent(/\/inspections$/)[0][1]!.body))).toMatchObject({
      test_type: 'appearance',
      laboratory_reference: null,
    });

    fireEvent.click(screen.getByRole('button', { name: t('quality.upload_certificate') }));
    fireEvent.change(screen.getByLabelText(new RegExp(t('quality.issuer'))), {
      target: { value: 'Laboratoire test' },
    });
    fireEvent.change(screen.getByLabelText(new RegExp(t('quality.issued_on'))), {
      target: { value: '2026-12-01' },
    });
    fireEvent.change(screen.getByLabelText(new RegExp(t('quality.certificate_file'))), {
      target: { files: [new File(['%PDF-1.4'], 'coa.pdf', { type: 'application/pdf' })] },
    });
    const uploads = screen.getAllByRole('button', { name: t('quality.upload_certificate') });
    fireEvent.click(uploads.find((button) => (button as HTMLButtonElement).type === 'submit')!);
    await waitFor(() => expect(sent(/\/certificates$/)).toHaveLength(1));
    const form = sent(/\/certificates$/)[0][1]!.body as FormData;
    expect(form.get('certificate_type')).toBe('analysis');
    expect(form.get('issuing_entity')).toBe('Laboratoire test');
    expect(form.get('issue_date')).toBe('2026-12-01');
    expect((form.get('document') as File).name).toBe('coa.pdf');
    expect(rawKeys()).toEqual([]);
  });

  it('asks for the pricing rules before suggesting, then saves them and a price', async () => {
    await open('/pricing', lang);
    expect(await screen.findByText(t('pricing.rules_missing'))).toBeTruthy();
    expect(await screen.findByText(t('pricing.why_basis'))).toBeTruthy();
    expect(screen.getByLabelText(t('pricing.basis_unset'))).toHaveProperty('checked', true);
    fireEvent.click(screen.getByLabelText(t('pricing.basis_markup')));
    fireEvent.change(screen.getByLabelText(t('pricing.rules_local_rate')), {
      target: { value: '22' },
    });
    fireEvent.click(screen.getByRole('button', { name: t('pricing.band_add') }));
    fireEvent.click(screen.getByRole('button', { name: t('pricing.band_add') }));
    const [firstUpTo] = screen.getAllByLabelText(t('pricing.band_up_to'));
    const [firstRate, secondRate] = screen.getAllByLabelText(t('pricing.band_rate'));
    fireEvent.change(firstRate, { target: { value: '20' } });
    fireEvent.change(secondRate, { target: { value: '10' } });
    // An open band before the last one is refused before it reaches the server.
    expect(screen.getByText(t('pricing.problem_band_open'))).toBeTruthy();
    fireEvent.change(firstUpTo, { target: { value: '700' } });
    fireEvent.click(screen.getAllByRole('button', { name: t('common.save') })[0]);
    await waitFor(() => {
      const put = (vi.mocked(fetch).mock.calls as [string, RequestInit][]).find(
        ([url, init]) => url.endsWith('/pricing/policy') && init?.method === 'PUT',
      );
      expect(JSON.parse(String(put?.[1].body))).toEqual({
        basis: 'cost_markup',
        local_rate: '0.2200',
        imported_rate: null,
        bands: [
          { up_to: '700', rate: '0.2000' },
          { up_to: null, rate: '0.1000' },
        ],
      });
    });

    fireEvent.click(screen.getByRole('button', { name: t('pricing.edit_price') }));
    fireEvent.change(screen.getByLabelText(t('pricing.selling_price')), {
      target: { value: '640' },
    });
    const editor = screen.getByLabelText(t('pricing.selling_price')).closest('form')!;
    fireEvent.click(within(editor).getByRole('button', { name: t('common.save') }));
    await waitFor(() => {
      const put = (vi.mocked(fetch).mock.calls as [string, RequestInit][]).find(
        ([url, init]) => url.includes('/pricing/products/') && init?.method === 'PUT',
      );
      expect(JSON.parse(String(put?.[1].body))).toEqual({ unit_price: '640' });
    });
    expect(rawKeys()).toEqual([]);
  });

  it("takes an order by phone with today's price, released stock and the credit limit", async () => {
    await open('/orders/new', lang);
    fireEvent.focus(await screen.findByPlaceholderText(t('desk.pharmacy_search')));
    fireEvent.click(await screen.findByRole('option', { name: /TEST Pharmacie du Centre/ }));
    expect(await screen.findByText(t('desk.credit_limit'))).toBeTruthy();
    fireEvent.focus(screen.getByPlaceholderText(t('desk.product_search')));
    fireEvent.click(await screen.findByRole('option', { name: /Amoxil/ }));
    const quantity = await screen.findByLabelText(t('desk.quantity_of', { name: 'Amoxil' }));
    fireEvent.change(quantity, { target: { value: '3' } });
    // Three boxes at 650.00 against a 1000.00 limit: warned, not stopped.
    expect(await screen.findByText(t('desk.short_line', { count: 2 }))).toBeTruthy();
    expect(screen.getByRole('status').textContent).toContain('950');
    fireEvent.click(screen.getByRole('button', { name: t('desk.place_order') }));
    await waitFor(() => {
      const calls = (vi.mocked(fetch).mock.calls as [string, RequestInit][])
        .filter(([, init]) => init?.method === 'POST')
        .map(([url]) => url.replace(/^.*\/api\/v1/, ''));
      expect(calls).toEqual([
        '/orders',
        `/orders/${ORDER.id}/submit`,
        `/orders/${ORDER.id}/confirm`,
      ]);
    });
    const [, init] = (vi.mocked(fetch).mock.calls as [string, RequestInit][]).find(
      ([url, request]) => url.endsWith('/api/v1/orders') && request?.method === 'POST',
    )!;
    expect(JSON.parse(String(init.body))).toEqual({
      pharmacy_id: PHARMACY.id,
      customer_reference: null,
      lines: [{ product_id: PRODUCT.id, quantity: 3 }],
    });
    expect((await screen.findAllByText('CMD-000123')).length).toBeGreaterThan(0);
    expect(rawKeys()).toEqual([]);
  });

  it('records a cheque and applies it to the invoice due first', async () => {
    const balance = {
      pharmacy_id: PHARMACY.id,
      pharmacy_code: 'TEST-PH-01',
      pharmacy_name: 'Pharmacie Test',
      currency_code: 'DZD',
      total_invoiced: '1500.00',
      total_paid: '0.00',
      outstanding: '1500.00',
      overdue: '1000.00',
      open_invoice_count: 2,
    };
    const invoice = (id: string, due: string, outstanding: string, overdue: boolean) => ({
      id,
      invoice_number: `FAC-${id}`,
      order_number: `ORD-${id}`,
      status: 'issued',
      currency_code: 'DZD',
      grand_total: outstanding,
      outstanding,
      overdue,
      issue_date: due,
      due_date: due,
    });
    let sent: { amount: string; allocations: { invoice_id: string; amount: string }[] } | null =
      null;
    vi.stubGlobal(
      'fetch',
      vi.fn((url: string, init?: RequestInit) => {
        const path = url.split('?')[0];
        const json = (body: unknown, status = 200) =>
          Promise.resolve(new Response(JSON.stringify(body), { status }));
        if (path.endsWith('/receivables/summary')) {
          return json({
            currency_code: 'DZD',
            outstanding: '1500.00',
            overdue: '1000.00',
            customers_with_balance: 1,
            overdue_invoice_count: 1,
          });
        }
        if (path.endsWith('/receivables/customers')) return json(page([balance]));
        if (path.endsWith('/v1/invoices')) {
          return json(
            page([
              invoice('2', '2027-02-01', '500.00', false),
              invoice('1', '2026-11-01', '1000.00', true),
            ]),
          );
        }
        if (path.endsWith('/v1/payments') && init?.method === 'POST') {
          sent = JSON.parse(String(init.body));
          return json(
            {
              id: 'pay-1',
              payment_number: 'PAY-2026-000001',
              amount: '1200.00',
              amount_unallocated: '0.00',
              payment_method: 'cheque',
              payment_date: '2026-12-12',
              external_reference: null,
              allocations: [],
            },
            201,
          );
        }
        if (path.endsWith('/v1/payments')) return json(page([]));
        return Promise.resolve(answer(url));
      }),
    );
    await open('/payments', lang);
    fireEvent.click(await screen.findByRole('button', { name: /Pharmacie Test/ }));
    fireEvent.change(await screen.findByLabelText(t('payments.amount'), { exact: false }), {
      target: { value: '1200' },
    });
    expect(
      (screen.getByLabelText(t('payments.apply_amount', { number: 'FAC-1' })) as HTMLInputElement)
        .value,
    ).toBe('1000.00');
    expect(
      (screen.getByLabelText(t('payments.apply_amount', { number: 'FAC-2' })) as HTMLInputElement)
        .value,
    ).toBe('200.00');
    fireEvent.click(screen.getByRole('button', { name: t('payments.save') }));
    expect(
      await screen.findByText(t('payments.saved', { number: 'PAY-2026-000001' })),
    ).toBeTruthy();
    expect(sent).toMatchObject({
      amount: '1200.00',
      payment_method: 'cheque',
      allocations: [
        { invoice_id: '1', amount: '1000.00' },
        { invoice_id: '2', amount: '200.00' },
      ],
    });
    expect(rawKeys()).toEqual([]);
  });

  it('raises a purchase order from the products linked to a supplier', async () => {
    const supplier = {
      id: 'sup-1',
      supplier_code: 'TEST-SUP',
      legal_name: 'TEST Fournisseur',
      display_name: null,
      country_code: 'DZ',
      business_phone: null,
      business_email: null,
      address: null,
      status: 'active',
    };
    const saved = {
      id: 'po-1',
      po_number: 'PO-000001',
      supplier_id: supplier.id,
      supplier_code: supplier.supplier_code,
      supplier_name: supplier.legal_name,
      status: 'draft',
      currency_code: 'DZD',
      subtotal: '1250.00',
      expected_delivery_date: null,
      supplier_reference: null,
      internal_note: null,
      created_by: ME.id,
      approved_by: null,
      created_at: '2026-12-12T10:00:00Z',
      lines: [],
      receipts: [],
    };
    vi.stubGlobal(
      'fetch',
      vi.fn((url: string, init?: RequestInit) => {
        const path = url.split('?')[0];
        const json = (body: unknown, status = 200) =>
          Promise.resolve(new Response(JSON.stringify(body), { status }));
        if (path.endsWith('/suppliers/sup-1/products')) return json([PRODUCT]);
        if (path.endsWith('/v1/suppliers')) return json(page([supplier]));
        if (path.endsWith('/purchase-orders/po-1/submit')) {
          return json({ ...saved, status: 'submitted' });
        }
        if (path.endsWith('/v1/purchase-orders') && init?.method === 'POST')
          return json(saved, 201);
        if (path.endsWith('/purchase-orders/po-1')) return json({ ...saved, status: 'submitted' });
        if (path.endsWith('/v1/purchase-orders')) return json(page([]));
        return Promise.resolve(answer(url));
      }),
    );
    await open('/purchase-orders', lang);
    fireEvent.click(await screen.findByRole('button', { name: t('purchasing.new_order') }));
    fireEvent.focus(screen.getByPlaceholderText(t('purchasing.supplier_search')));
    fireEvent.click(await screen.findByRole('option', { name: /TEST Fournisseur/ }));
    const picker = await screen.findByLabelText(t('purchasing.add_product'));
    fireEvent.change(picker, { target: { value: PRODUCT.id } });
    fireEvent.click(screen.getByRole('button', { name: t('purchasing.add') }));
    fireEvent.change(screen.getByLabelText(t('purchasing.quantity')), {
      target: { value: '10' },
    });
    fireEvent.change(screen.getByLabelText(t('purchasing.unit_cost_ht')), {
      target: { value: '125' },
    });
    fireEvent.click(screen.getByRole('button', { name: t('purchasing.send_for_approval') }));
    expect(await screen.findByText(t('purchasing.someone_else_approves'))).toBeTruthy();
    const [, init] = (vi.mocked(fetch).mock.calls as [string, RequestInit][]).find(
      ([url, request]) => url.endsWith('/v1/purchase-orders') && request?.method === 'POST',
    )!;
    expect(JSON.parse(String(init.body))).toEqual({
      supplier_id: 'sup-1',
      expected_delivery_date: null,
      supplier_reference: null,
      internal_note: null,
      lines: [{ product_id: PRODUCT.id, quantity: 10, unit_cost: '125.00' }],
    });
    expect(screen.queryByRole('button', { name: t('purchasing.approve') })).toBeNull();
    expect(rawKeys()).toEqual([]);
  });

  it('receives an approved order lot by lot into a chosen depot and location', async () => {
    const approved = {
      id: 'po-2',
      po_number: 'PO-000002',
      supplier_id: 'sup-1',
      supplier_code: 'TEST-SUP',
      supplier_name: 'TEST Fournisseur',
      status: 'approved',
      currency_code: 'DZD',
      subtotal: '1250.00',
      expected_delivery_date: null,
      supplier_reference: null,
      internal_note: null,
      created_by: 'someone-else',
      approved_by: ME.id,
      created_at: '2026-12-12T10:00:00Z',
      lines: [
        {
          id: 'line-1',
          product_id: PRODUCT.id,
          product_code: 'AMOX-500',
          product_name: 'Amoxil',
          ordered_quantity: 10,
          received_quantity: 0,
          remaining_quantity: 10,
          unit_cost: '125.00',
          line_subtotal: '1250.00',
        },
      ],
      receipts: [],
    };
    vi.stubGlobal(
      'fetch',
      vi.fn((url: string, init?: RequestInit) => {
        const path = url.split('?')[0];
        const json = (body: unknown, status = 200) =>
          Promise.resolve(new Response(JSON.stringify(body), { status }));
        if (path.endsWith('/purchase-orders/po-2/deliveries') && init?.method === 'POST') {
          return json({ id: 'rcv-1', receipt_number: 'RCV-000001' }, 201);
        }
        if (path.endsWith('/purchase-orders/po-2')) return json(approved);
        if (path.endsWith('/v1/purchase-orders')) return json(page([approved]));
        return Promise.resolve(answer(url));
      }),
    );
    await open('/purchase-orders', lang);
    fireEvent.click(await screen.findByRole('button', { name: /PO-000002/ }));
    fireEvent.click(await screen.findByRole('button', { name: t('purchasing.receive') }));
    const depot = await screen.findByLabelText(t('purchasing.depot'), { exact: false });
    await screen.findByRole('option', { name: /ALG-01/ });
    fireEvent.change(depot, { target: { value: DEPOT.id } });
    await screen.findByRole('option', { name: /COLD-A1/ });
    fireEvent.change(screen.getByLabelText(t('purchasing.location'), { exact: false }), {
      target: { value: LOCATION.id },
    });
    fireEvent.change(screen.getByLabelText(t('purchasing.arrived')), { target: { value: '4' } });
    fireEvent.change(screen.getByLabelText(t('purchasing.batch_number')), {
      target: { value: 'LOT-A1' },
    });
    fireEvent.change(screen.getByLabelText(t('purchasing.expiry_date')), {
      target: { value: '2028-06-30' },
    });
    fireEvent.click(screen.getByRole('button', { name: t('purchasing.receive_save') }));
    expect(
      await screen.findByText(t('purchasing.done_receive', { number: 'RCV-000001' })),
    ).toBeTruthy();
    const [, init] = (vi.mocked(fetch).mock.calls as [string, RequestInit][]).find(([url]) =>
      url.endsWith('/deliveries'),
    )!;
    const body = JSON.parse(String(init.body));
    expect(body).toMatchObject({
      warehouse_id: DEPOT.id,
      location_id: LOCATION.id,
      supplier_document_reference: null,
      lines: [
        {
          purchase_order_line_id: 'line-1',
          quantity: 4,
          batch_number: 'LOT-A1',
          expiry_date: '2028-06-30',
          manufacture_date: null,
        },
      ],
    });
    expect(body.idempotency_key.length).toBeGreaterThanOrEqual(8);
    expect(rawKeys()).toEqual([]);
  });

  it('invoices a delivered order and sends the user to add the missing NIF and RC', async () => {
    const delivered = { ...ORDER, status: 'delivered', allocation_status: 'allocated' };
    const draft = {
      id: 'inv-1',
      invoice_number: 'FAC-2026-000001',
      status: 'draft',
      issue_date: null,
    };
    let created = false;
    vi.stubGlobal(
      'fetch',
      vi.fn((url: string, init?: RequestInit) => {
        const path = url.split('?')[0];
        const json = (body: unknown, status = 200) =>
          Promise.resolve(new Response(JSON.stringify(body), { status }));
        if (path.endsWith(`/orders/${ORDER.id}/invoice`)) {
          created = true;
          return json(draft, 201);
        }
        if (path.endsWith('/invoices/inv-1/issue')) {
          return json(
            {
              error: {
                code: 'invoice_buyer_ids_missing',
                message: "Add the pharmacy's NIF and RC before issuing this invoice.",
                details: { missing: ['NIF', 'RC'] },
              },
            },
            409,
          );
        }
        if (path.endsWith('/v1/invoices')) return json(page(created ? [draft] : []));
        if (path.endsWith('/v1/orders') && init?.method !== 'POST') return json(page([delivered]));
        return Promise.resolve(answer(url));
      }),
    );
    await open(`/orders?order=${ORDER.id}`, lang);
    expect(await screen.findByText(t('desk.invoice_none'))).toBeTruthy();
    expect(screen.getByText(t('desk.invoice_no_tax'))).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: t('desk.invoice_create') }));
    fireEvent.click(await screen.findByRole('button', { name: t('desk.invoice_issue') }));
    expect(
      await screen.findByText(t('desk.error_buyer_ids', { numbers: 'NIF + RC' }), { exact: false }),
    ).toBeTruthy();
    expect(screen.getByRole('link', { name: t('desk.open_pharmacy') }).getAttribute('href')).toBe(
      `/pharmacies/${PHARMACY.id}`,
    );
    expect(rawKeys()).toEqual([]);
  });

  it("lets an administrator reset someone else's two-step sign-in, after asking", async () => {
    await open('/settings/users', lang);
    await screen.findByText('pharmacist@example.test');
    const [reset] = screen.getAllByRole('button', { name: t('admin.mfa_reset') });
    fireEvent.click(reset);
    fireEvent.click(screen.getByRole('button', { name: t('admin.mfa_reset_confirm') }));
    expect(await screen.findByText(t('admin.mfa_reset_done'))).toBeTruthy();
  });

  it('asks for the code at sign-in when the account has two-step on', async () => {
    let tries = 0;
    vi.stubGlobal(
      'fetch',
      vi.fn((url: string) => {
        if (url.endsWith('/auth/me')) {
          return Promise.resolve(
            new Response(JSON.stringify({ error: { code: 'unauthenticated', message: '' } }), {
              status: 401,
            }),
          );
        }
        if (url.endsWith('/auth/login')) {
          tries += 1;
          return Promise.resolve(
            tries === 1
              ? new Response(JSON.stringify({ error: { code: 'mfa_required', message: '' } }), {
                  status: 401,
                })
              : new Response(JSON.stringify(ME), { status: 200 }),
          );
        }
        return Promise.resolve(answer(url));
      }),
    );
    await open('/login', lang);
    fireEvent.change(await screen.findByLabelText(t('auth.email')), {
      target: { value: 'admin@example.test' },
    });
    fireEvent.change(screen.getByLabelText(t('auth.password')), {
      target: { value: 'a-long-passphrase' },
    });
    fireEvent.click(screen.getByRole('button', { name: t('auth.sign_in') }));
    const code = await screen.findByLabelText(t('auth.mfa_code'));
    fireEvent.change(code, { target: { value: '123 456' } });
    fireEvent.click(screen.getByRole('button', { name: t('auth.sign_in') }));
    await waitFor(() => expect(tries).toBe(2));
    const sent = (vi.mocked(fetch).mock.calls as [string, RequestInit][])
      .filter(([url]) => url.endsWith('/auth/login'))
      .map(([, init]) => JSON.parse(String(init.body)) as Record<string, string>);
    expect(sent[0].mfa_code).toBeUndefined();
    expect(sent[1].mfa_code).toBe('123456');
  });
});
