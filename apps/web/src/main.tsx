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
const tab = params.get('tab') === 'search' ? 'search' : 'home';
const role = (params.get('role') ?? 'owner') as RoleKey;

/** The overdue total rides in the sidebar, where it is visible without a click. */
function overdueCount() {
  return summarise(demoActions(), Date.now()).overdue;
}

function Workspace() {
  const { t } = useTranslation();
  if (view === 'actions') {
    return (
      <AppShell
        title={t('actions.title')}
        subtitle={t('actions.subtitle')}
        activeNav="nav.actions"
        badges={{ 'nav.actions': overdueCount() }}
        masthead={<OverdueMasthead count={overdueCount()} />}
      >
        <ActionCenterPage viewerRole={role} />
      </AppShell>
    );
  }
  return (
    <AppShell
      title={t('receiving.title')}
      subtitle={t('receiving.subtitle')}
      activeNav="nav.receiving"
      badges={{ 'nav.actions': overdueCount() }}
    >
      <ReceivingPage />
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
