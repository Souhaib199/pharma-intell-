import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';

import './lib/i18n';
import './styles/index.css';
import { AppShell } from './app/AppShell';
import { ActionCenterPage, OverdueMasthead } from './features/actions/ActionCenterPage';
import { demoActions } from './features/actions/demo-actions';
import { summarise } from './features/actions/action-data';
import type { RoleKey } from './features/actions/action-data';
import { InvoiceIntakePage } from './features/accounting/InvoiceIntakePage';
import { OwnerPage } from './features/owner/OwnerPage';
import { PricingPage } from './features/pricing/PricingPage';
import { PutAwayPage } from './features/warehouse/PutAwayPage';
import { QualityReviewPage } from './features/quality/QualityReviewPage';
import { ReceivingPage } from './features/quality/ReceivingPage';
import { PortalApp } from './features/portal/PortalApp';

const queryClient = new QueryClient({
  defaultOptions: {
    queries: { staleTime: 30_000, retry: 1, refetchOnWindowFocus: false },
  },
});

// Until routing lands, the surface is chosen by query string. The internal
// workspace and the pharmacy portal are different audiences with different
// authentication, so they are separate trees rather than one app with flags.
const params = new URLSearchParams(window.location.search);
const view = params.get('view');
const tabParam = params.get('tab');
const tab = tabParam === 'search' || tabParam === 'orders' ? tabParam : 'home';
const role = (params.get('role') ?? 'owner') as RoleKey;

/** The overdue total rides in the sidebar, where it is visible without a click. */
function overdueCount() {
  return summarise(demoActions(), Date.now()).overdue;
}

/** Each internal surface, keyed by ?view=. Routing proper comes with auth. */
const SCREENS = {
  actions: { nav: 'nav.actions', title: 'actions.title', sub: 'actions.subtitle' },
  warehouse: { nav: 'nav.warehouse', title: 'warehouse.title', sub: 'warehouse.subtitle' },
  accounting: { nav: 'nav.accounting', title: 'accounting.title', sub: 'accounting.subtitle' },
  pricing: { nav: 'nav.pricing', title: 'pricing.title', sub: 'pricing.subtitle' },
  owner: { nav: 'nav.owner', title: 'owner.title', sub: 'owner.subtitle' },
  quality: { nav: 'nav.quality', title: 'quality.review_title', sub: 'quality.review_subtitle' },
  receiving: { nav: 'nav.receiving', title: 'receiving.title', sub: 'receiving.subtitle' },
} as const;

type ScreenKey = keyof typeof SCREENS;

function body(key: ScreenKey) {
  switch (key) {
    case 'actions':
      return <ActionCenterPage viewerRole={role} />;
    case 'warehouse':
      return <PutAwayPage />;
    case 'accounting':
      return <InvoiceIntakePage />;
    case 'pricing':
      return <PricingPage />;
    case 'owner':
      return <OwnerPage />;
    case 'quality':
      return <QualityReviewPage />;
    default:
      return <ReceivingPage />;
  }
}

function Workspace() {
  const { t } = useTranslation();
  const key: ScreenKey = view && view in SCREENS ? (view as ScreenKey) : 'receiving';
  const screen = SCREENS[key];
  return (
    <AppShell
      title={t(screen.title)}
      subtitle={t(screen.sub)}
      activeNav={screen.nav}
      badges={{ 'nav.actions': overdueCount() }}
      masthead={key === 'actions' ? <OverdueMasthead count={overdueCount()} /> : undefined}
    >
      {body(key)}
    </AppShell>
  );
}

const root = document.getElementById('root');
if (root) {
  createRoot(root).render(
    <StrictMode>
      <QueryClientProvider client={queryClient}>
        {view === 'portal' ? <PortalApp tab={tab} /> : <Workspace />}
      </QueryClientProvider>
    </StrictMode>,
  );
}
