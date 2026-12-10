import { Navigate, Route, Routes, useLocation } from 'react-router-dom';
import { useTranslation } from 'react-i18next';

import { AppShell } from './AppShell';
import { useAuth } from '../features/auth/AuthProvider';
import { LoginPage } from '../features/auth/LoginPage';
import { RequireAuth, RequirePermission } from '../features/auth/RequireAuth';
import { landingFor, primaryRole, screenAt } from '../features/auth/session';
import { ActionCenterPage, OverdueMasthead } from '../features/actions/ActionCenterPage';
import { demoActions } from '../features/actions/demo-actions';
import { summarise } from '../features/actions/action-data';
import { InvoiceIntakePage } from '../features/accounting/InvoiceIntakePage';
import { OwnerPage } from '../features/owner/OwnerPage';
import { PricingPage } from '../features/pricing/PricingPage';
import { PutAwayPage } from '../features/warehouse/PutAwayPage';
import { QualityReviewPage } from '../features/quality/QualityReviewPage';
import { ReceivingPage } from '../features/quality/ReceivingPage';
import { PortalApp } from '../features/portal/PortalApp';
import { PortalAuthProvider, usePortalAuth } from '../features/portal/PortalAuthProvider';
import { PortalLoginPage } from '../features/portal/PortalLoginPage';

/** The overdue total rides in the rail, where it is visible without a click. */
function overdueCount() {
  return summarise(demoActions(), Date.now()).overdue;
}

/**
 * The shell around every staff screen.
 *
 * Title and subtitle come from the screen table rather than from each page, so
 * the rail's label, the route's guard and the heading cannot drift apart.
 */
function Workspace({ children }: { children: React.ReactNode }) {
  const { t } = useTranslation();
  const { pathname } = useLocation();
  const screen = screenAt(pathname);
  const overdue = overdueCount();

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
  if (state.status === 'anonymous') return <Navigate to="/portal/login" replace />;
  return <PortalApp />;
}

/** The portal is its own realm: separate session, separate provider. */
function PortalRoutes() {
  return (
    <PortalAuthProvider>
      <Routes>
        <Route path="login" element={<PortalLoginPage />} />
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
  { path: '/pricing', permission: 'pricing.read', element: <PricingPage /> },
  { path: '/accounting', permission: 'purchasing.read', element: <InvoiceIntakePage /> },
  { path: '/owner', permission: 'intelligence.read', element: <OwnerPage /> },
];

export function AppRoutes() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/portal/*" element={<PortalRoutes />} />

      <Route element={<RequireAuth />}>
        <Route path="/" element={<Landing />} />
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
