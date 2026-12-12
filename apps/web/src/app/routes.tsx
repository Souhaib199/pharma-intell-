import { Navigate, Route, Routes, useLocation } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { useQuery } from '@tanstack/react-query';

import { api } from '../lib/api/client';

import { AppShell } from './AppShell';
import { AccountPage } from '../features/account/AccountPage';
import { AuditPage } from '../features/admin/AuditPage';
import { CompanyPage } from '../features/admin/CompanyPage';
import { DepotsPage } from '../features/admin/DepotsPage';
import { RolesPage } from '../features/admin/RolesPage';
import { UsersPage } from '../features/admin/UsersPage';
import { useAuth } from '../features/auth/AuthProvider';
import { LoginPage } from '../features/auth/LoginPage';
import { RequireAuth, RequirePermission } from '../features/auth/RequireAuth';
import { landingFor, primaryRole, screenAt } from '../features/auth/session';
import { ActionCenterPage, OverdueMasthead } from '../features/actions/ActionCenterPage';
import { InvoiceIntakePage } from '../features/accounting/InvoiceIntakePage';
import { PaymentsPage } from '../features/payments/PaymentsPage';
import { PurchaseOrdersPage } from '../features/purchasing/PurchaseOrdersPage';
import { NewOrderPage } from '../features/desk/NewOrderPage';
import { OrderDeskPage } from '../features/desk/OrderDeskPage';
import { OwnerPage } from '../features/owner/OwnerPage';
import { PricingPage } from '../features/pricing/PricingPage';
import { DeliveryNotePage } from '../features/print/DeliveryNotePage';
import { InvoicePage } from '../features/print/InvoicePage';
import { LabelSheetPage } from '../features/print/LabelSheetPage';
import { PutAwayPage } from '../features/warehouse/PutAwayPage';
import { NearExpiryPage } from '../features/stock/NearExpiryPage';
import { ReorderPointsPage } from '../features/stock/ReorderPointsPage';
import { DestructionsPage } from '../features/stock/DestructionsPage';
import { DocumentsPage } from '../features/compliance/DocumentsPage';
import { ImportsPage } from '../features/imports/ImportsPage';
import { PharmaciesPage } from '../features/parties/PharmaciesPage';
import { PharmacyPage } from '../features/parties/PharmacyPage';
import { SupplierPage } from '../features/parties/SupplierPage';
import { SuppliersPage } from '../features/parties/SuppliersPage';
import { ProductPage } from '../features/products/ProductPage';
import { ProductsPage } from '../features/products/ProductsPage';
import { QualityReviewPage } from '../features/quality/QualityReviewPage';
import { ReceivingPage } from '../features/quality/ReceivingPage';
import { PortalApp } from '../features/portal/PortalApp';
import { PortalAuthProvider, usePortalAuth } from '../features/portal/PortalAuthProvider';
import { PortalLoginPage } from '../features/portal/PortalLoginPage';
import { PortalActivatePage } from '../features/portal/PortalActivatePage';
import { PortalResetPage } from '../features/portal/PortalResetPage';
import { PortalWelcomePage } from '../features/portal/PortalWelcomePage';

/**
 * The overdue total rides in the rail, where it is visible without a click.
 *
 * Counted by the server over everything in scope. It sits on every screen,
 * so a number that only described the action queue's current page would be
 * wrong nearly everywhere it appeared.
 */
function useOverdueCount(): number {
  const { data } = useQuery({
    queryKey: ['actions', 'summary'],
    queryFn: () => api.get('/api/v1/actions/summary'),
    // The rail is always on screen; a minute-old count is fine and a
    // request per navigation is not.
    staleTime: 60_000,
  });
  return (data as { overdue?: number } | undefined)?.overdue ?? 0;
}

const ACCOUNT_SCREEN = {
  path: '/account',
  title: 'account.page_title',
  subtitle: 'account.page_subtitle',
} as const;

/**
 * The shell around every staff screen.
 *
 * Title and subtitle come from the screen table rather than from each page, so
 * the rail's label, the route's guard and the heading cannot drift apart.
 */
function Workspace({ children }: { children: React.ReactNode }) {
  const { t } = useTranslation();
  const { pathname } = useLocation();
  // The account page belongs to everyone, so it is not in the nav table.
  const screen = pathname === ACCOUNT_SCREEN.path ? ACCOUNT_SCREEN : screenAt(pathname);
  const overdue = useOverdueCount();

  return (
    <AppShell
      title={screen ? t(screen.title) : t('app.name')}
      subtitle={screen ? t(screen.subtitle) : undefined}
      badges={{ 'nav.actions': overdue }}
      masthead={pathname === '/actions' ? <OverdueMasthead count={overdue} /> : undefined}
    >
      {children}
    </AppShell>
  );
}

/** Sends a signed-in person to their first available screen. */
function Landing() {
  const { t } = useTranslation();
  const { state } = useAuth();

  if (state.status === 'loading') return null;
  if (state.status === 'anonymous') return <Navigate to="/login" replace />;

  const destination = landingFor(state.session);
  if (destination) return <Navigate to={destination} replace />;

  return (
    <div className="grid min-h-screen place-items-center bg-board px-6">
      <p className="max-w-sm text-center text-sm text-ink-600">{t('auth.no_screens')}</p>
    </div>
  );
}

/** The action centre needs to know whose queue the viewer works out of. */
function ActionCenterRoute() {
  const { state } = useAuth();
  const session = state.status === 'authenticated' ? state.session : null;
  return <ActionCenterPage viewerRole={primaryRole(session)} />;
}

function PortalGate() {
  const { state } = usePortalAuth();
  if (state.status === 'loading') return null;
  // Someone with no session is shown what this is before being asked for a
  // password: most of them arrived from a link and do not have one yet.
  if (state.status === 'anonymous') return <Navigate to="/portal/welcome" replace />;
  return <PortalApp />;
}

/** The portal is its own realm: separate session, separate provider. */
function PortalRoutes() {
  return (
    <PortalAuthProvider>
      <Routes>
        <Route path="login" element={<PortalLoginPage />} />
        <Route path="welcome" element={<PortalWelcomePage />} />
        <Route path="welcome/:depot" element={<PortalWelcomePage />} />
        <Route path="activate" element={<PortalActivatePage />} />
        <Route path="reset" element={<PortalResetPage />} />
        <Route path="*" element={<PortalGate />} />
      </Routes>
    </PortalAuthProvider>
  );
}

/** One route per screen, each behind the single permission that reveals it. */
const STAFF_SCREENS: readonly { path: string; permission: string; element: React.ReactNode }[] = [
  { path: '/receiving', permission: 'quality.read', element: <ReceivingPage /> },
  { path: '/warehouse', permission: 'inventory.manage', element: <PutAwayPage /> },
  { path: '/actions', permission: 'actions.read', element: <ActionCenterRoute /> },
  { path: '/quality', permission: 'quality.release', element: <QualityReviewPage /> },
  { path: '/near-expiry', permission: 'inventory.read', element: <NearExpiryPage /> },
  { path: '/reorder', permission: 'inventory.read', element: <ReorderPointsPage /> },
  { path: '/destructions', permission: 'inventory.read', element: <DestructionsPage /> },
  { path: '/documents', permission: 'tenant.read', element: <DocumentsPage /> },
  { path: '/products', permission: 'products.read', element: <ProductsPage /> },
  { path: '/products/:productId', permission: 'products.read', element: <ProductPage /> },
  { path: '/imports', permission: 'products.read', element: <ImportsPage /> },
  { path: '/pharmacies', permission: 'pharmacies.read', element: <PharmaciesPage /> },
  {
    path: '/pharmacies/:pharmacyId',
    permission: 'pharmacies.read',
    element: <PharmacyPage />,
  },
  { path: '/suppliers', permission: 'suppliers.read', element: <SuppliersPage /> },
  { path: '/suppliers/:supplierId', permission: 'suppliers.read', element: <SupplierPage /> },
  { path: '/orders', permission: 'orders.manage', element: <OrderDeskPage /> },
  { path: '/orders/new', permission: 'orders.manage', element: <NewOrderPage /> },
  { path: '/pricing', permission: 'pricing.read', element: <PricingPage /> },
  { path: '/purchase-orders', permission: 'purchasing.read', element: <PurchaseOrdersPage /> },
  { path: '/accounting', permission: 'purchasing.read', element: <InvoiceIntakePage /> },
  { path: '/payments', permission: 'payments.read', element: <PaymentsPage /> },
  { path: '/owner', permission: 'intelligence.read', element: <OwnerPage /> },
  { path: '/settings/company', permission: 'tenant.read', element: <CompanyPage /> },
  { path: '/settings/users', permission: 'users.read', element: <UsersPage /> },
  { path: '/settings/roles', permission: 'roles.read', element: <RolesPage /> },
  { path: '/settings/depots', permission: 'warehouses.read', element: <DepotsPage /> },
  { path: '/settings/audit', permission: 'audit.read', element: <AuditPage /> },
];

/** The printable documents, each behind the permission that reads it. */
const PRINT_SCREENS: readonly { path: string; permission: string; element: React.ReactNode }[] = [
  {
    path: '/print/deliveries/:deliveryId',
    permission: 'deliveries.read',
    element: <DeliveryNotePage />,
  },
  { path: '/print/invoices/:invoiceId', permission: 'invoices.read', element: <InvoicePage /> },
  { path: '/print/labels', permission: 'inventory.read', element: <LabelSheetPage /> },
];

export function AppRoutes() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/portal/*" element={<PortalRoutes />} />

      <Route element={<RequireAuth />}>
        <Route path="/" element={<Landing />} />
        <Route
          path={ACCOUNT_SCREEN.path}
          element={
            <Workspace>
              <AccountPage />
            </Workspace>
          }
        />
        {/* Documents open outside the workspace shell: the rail, the
            masthead and the nav have no business on a page whose only job
            is to become paper. */}
        {PRINT_SCREENS.map((screen) => (
          <Route key={screen.path} element={<RequirePermission permission={screen.permission} />}>
            <Route path={screen.path} element={screen.element} />
          </Route>
        ))}
        {STAFF_SCREENS.map((screen) => (
          <Route key={screen.path} element={<RequirePermission permission={screen.permission} />}>
            <Route path={screen.path} element={<Workspace>{screen.element}</Workspace>} />
          </Route>
        ))}
        {/* An unknown path inside the application goes home, not to a dead end. */}
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  );
}

export { STAFF_SCREENS };
